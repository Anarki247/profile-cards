"""Verify a closed PR against a credited commit on the upstream default branch."""
from datetime import datetime
import re

from .common import Problem


def _patch(files):
    # Require a complete, single page of text changes. Never equate two missing
    # patches (binary files, large diffs) or match a subset of a larger commit.
    if not isinstance(files, list) or not 0 < len(files) < 100:
        return None
    changes = {}
    for file in files:
        name, patch = file["filename"], file.get("patch")
        if (not name or name in changes or not patch or not patch.startswith("@@ ")
                or not re.fullmatch("[0-9a-f]{40}", file["sha"])
                or file["status"] not in ("added", "removed", "modified", "renamed")
                or (file["status"] == "renamed" and not file.get("previous_filename"))):
            return None
        lines = patch.split("\n")
        added = sum(line.startswith("+") for line in lines)
        removed = sum(line.startswith("-") for line in lines)
        if added + removed == 0 or (added, removed) != (file["additions"], file["deletions"]):
            return None
        changes[name] = (file.get("previous_filename"), file["status"], file["sha"], patch)
    return changes


class _Adoptions:
    """Optional evidence only. Keep the GitHub state even on a verified match."""

    def __init__(self, get, profile):
        self.get = get
        self.login = profile["login"]
        self.user_id = profile.get("id")
        self.remaining = 24
        self.commits = {}
        self.patches = {}
        self.listed = {}
        self.used = set()

    def _read(self, path, **params):
        if not self.remaining:
            raise Problem("Adoption lookup budget exhausted.")
        self.remaining -= 1
        return self.get(path, per_page=100, **params)

    def _author(self, record):
        author = record.get("author") or {}
        return (author.get("id") == self.user_id
                and author.get("login", "").casefold() == self.login.casefold())

    def _listed(self, repo):
        # Only spend requests on the contributor list after a full patch match.
        if repo not in self.listed:
            for page in range(1, 6):
                rows = self._read(f"repos/{repo}/contributors", page=page)
                if not isinstance(rows, list):
                    return False
                if any(row.get("id") == self.user_id and row.get("contributions", 0) > 0
                       for row in rows):
                    self.listed[repo] = True
                    return True
                if len(rows) < 100:
                    break
            self.listed[repo] = False
        return self.listed[repo]

    def _candidates(self, repo, pull):
        # Try the original SHA first, then the commits nearest to closure. Avoid
        # spending the entire request budget on one busy upstream.
        closed = datetime.fromisoformat(pull["closed_at"].replace("Z", "+00:00"))
        ranked = []
        for row in self.commits[repo]:
            original = row["sha"] == pull["head"]["sha"]
            date = row["commit"]["committer"]["date"]
            if original or date >= pull["created_at"]:
                when = datetime.fromisoformat(date.replace("Z", "+00:00"))
                ranked.append((not original, abs(when - closed), row["sha"]))
        return [sha for _, _, sha in sorted(ranked)[:5]]

    def check(self, entry, pull=None, files=None):
        if entry["state"] != "closed" or not self.user_id or not self.remaining:
            return
        repo = entry["repo"]
        path = f"repos/{repo}/pulls/{entry['number']}"
        upstream = f"repos/{repo}/commits"
        try:
            # No sha parameter: GitHub lists commits reachable from the default
            # branch. Looking up a PR head by SHA alone would include fork commits.
            if repo not in self.commits:
                rows = self._read(upstream, author=self.login)
                self.commits[repo] = [c for c in rows if self._author(c)
                                      and len(c["parents"]) == 1
                                      and re.fullmatch("[0-9a-f]{40}", c["sha"])]
            if not self.commits[repo]:
                return
            if pull is None:
                pull = self._read(path)
            if (pull["state"] != "closed" or pull["merged_at"] is not None
                    or pull["user"]["id"] != self.user_id or pull["number"] != entry["number"]
                    or pull["base"]["repo"]["full_name"].casefold() != repo.casefold()
                    or pull["base"]["ref"] != pull["base"]["repo"]["default_branch"]
                    or not 0 < pull["changed_files"] < 100):
                return
            if files is None:
                files = self._read(path + "/files")
            expected = _patch(files)
            if not expected or len(expected) != pull["changed_files"]:
                return
            for sha in self._candidates(repo, pull):
                key = (repo, sha)
                if key in self.used:
                    continue
                if key not in self.patches:
                    commit = self._read(upstream + "/" + sha)
                    if commit["sha"] != sha or not self._author(commit):
                        continue
                    self.patches[key] = _patch(commit["files"])
                if self.patches[key] == expected:
                    # A resubmission merged under the same author's account
                    # already counts as a merged PR, not a second adoption.
                    related = self._read(upstream + "/" + sha + "/pulls")
                    if (not isinstance(related, list) or len(related) >= 100
                            or any(pr["merged_at"] and pr["user"]["id"] == self.user_id
                                   for pr in related)):
                        continue
                    if not self._listed(repo):
                        return
                    entry["adopted_sha"] = sha
                    self.used.add(key)
                    return
        except Problem as exc:
            if str(exc).endswith((" HTTP 403", " HTTP 429")):
                self.remaining = 0
        except (KeyError, TypeError, AttributeError, ValueError):
            return
