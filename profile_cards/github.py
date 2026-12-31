"""Collect public GitHub profile statistics via the REST API."""

from collections import Counter
from datetime import date, datetime, timedelta, timezone
import re
from urllib.parse import urlencode

from .adoption import _Adoptions
from .common import Problem, number, fetch, clean


_API = "https://api.github.com/"
_LOGIN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,38}")
_REPO = re.compile(r"([A-Za-z0-9_-]+)/([A-Za-z0-9_.-]+)")
_LANGUAGE_PRS = 12
_LANGUAGES = {
    "go": "Go", "ts": "TypeScript", "tsx": "TypeScript", "cts": "TypeScript",
    "mts": "TypeScript", "py": "Python", "pyi": "Python", "rs": "Rust",
    "js": "JavaScript", "jsx": "JavaScript", "cjs": "JavaScript", "mjs": "JavaScript",
    "java": "Java", "kt": "Kotlin", "cs": "C#", "c": "C", "cpp": "C++",
    "cc": "C++", "hpp": "C++", "rb": "Ruby", "php": "PHP", "swift": "Swift",
    "dart": "Dart", "vue": "Vue", "html": "HTML", "css": "CSS", "sql": "SQL",
    "sh": "Shell", "ps1": "PowerShell", "lua": "Lua", "zig": "Zig", "ex": "Elixir",
}


def _require(condition):
    if not condition:
        raise Problem("GitHub returned incomplete, inconsistent or unexpected public data. Retry later.")


def _repo_name(name):
    match = _REPO.fullmatch(name)
    _require(match and match[2] not in (".", ".."))
    return name


def _public_name(repo):
    _require(repo["private"] is False and repo.get("visibility", "public") == "public")
    return _repo_name(repo["full_name"])


class _Client:
    def __init__(self, token):
        self.token = token.strip()

    def get(self, path, **params):
        # Paths are constructed locally. Never send a token to a URL from a response.
        url = _API + path + ("?" + urlencode(params) if params else "")
        headers = {"Accept": "application/vnd.github+json"}
        if self.token:
            try:
                return fetch(url, "GitHub " + path,
                             headers={**headers, "Authorization": "Bearer " + self.token})
            except Problem as exc:
                # An Actions installation may have narrower access than a public reader.
                if not str(exc).endswith((" HTTP 401", " HTTP 403", " HTTP 404", " HTTP 422")):
                    raise
        return fetch(url, "GitHub " + path, headers=headers)

    def search_page(self, kind, query, *, page=1, size=100):
        sort = "committer-date" if kind == "commits" else "created"
        batch = self.get("search/" + kind, q=query, sort=sort, order="desc",
                         page=page, per_page=size)
        rows = batch["items"]
        total = number(batch["total_count"])
        _require(batch["incomplete_results"] is False and isinstance(rows, list)
                 and len(rows) == min(size, total - (page-1)*size))
        return total, rows

    def search(self, kind, query, start=None, end=None):
        """Yield newest first, checking each page and disjoint date partition."""
        field = "committer-date" if kind == "commits" else "created"
        terms = query if start is None else f"{query} {field}:{start}..{end}"
        total, rows = self.search_page(kind, terms)
        if total > 1000:
            # GitHub exposes at most 1,000 matches per search. Never silently
            # replace a complete profile with the first thousand results.
            start = start or date(1970, 1, 1)
            end = end or datetime.now(timezone.utc).date()
            if start >= end:
                raise Problem("More than 1,000 GitHub search results in one day.")
            mid = start + (end - start) // 2
            newer = yield from self.search(kind, query, mid + timedelta(days=1), end)
            older = yield from self.search(kind, query, start, mid)
            _require(newer + older == total)
        else:
            yield from rows
            for page in range(2, (total + 99) // 100 + 1):
                count, rows = self.search_page(kind, terms, page=page)
                _require(count == total)
                yield from rows
        return total


def _repositories(client, login):
    repos, seen = {}, set()
    page = 1
    while True:
        rows = client.get(f"users/{login}/repos", type="owner", sort="full_name",
                          page=page, per_page=100)
        _require(isinstance(rows, list) and len(rows) <= 100)
        for repo in rows:
            ident = number(repo["id"])
            _require(ident not in seen)
            seen.add(ident)
            if repo["fork"] is False and repo["private"] is False:
                name = _public_name(repo)
                _require(name.split("/")[0].casefold() == login.casefold() and name not in repos)
                repos[name] = number(repo["stargazers_count"])
        if len(rows) < 100:
            return repos
        page += 1


def _commits(client, login, author):
    counts, seen = Counter(), set()
    for row in client.search("commits", author):
        # The repository owner and git committer need not be the author.
        _require(row["author"]["login"].casefold() == login.casefold())
        name = _public_name(row["repository"])
        key = (name.casefold(), row["sha"])
        _require(key not in seen and isinstance(row["sha"], str) and row["sha"])
        seen.add(key)
        counts[name] += 1
    return dict(counts)


def _pulls(client, login, query):
    pulls, seen, projects, details = [], set(), {}, {}
    for row in client.search("issues", query):
        num = number(row["number"])
        _require(num > 0 and row["user"]["login"].casefold() == login.casefold())
        prefix = _API + "repos/"
        _require(row["repository_url"].startswith(prefix))
        name = _repo_name(row["repository_url"][len(prefix):])
        key = name.casefold()
        _require(key.split("/")[0] != login.casefold() and (key, num) not in seen)
        seen.add((key, num))

        # Share one visibility check and star count across every PR in a project.
        if key not in projects:
            repo = client.get("repos/" + name)
            canonical = _public_name(repo)
            _require(canonical.casefold() == key)
            projects[key] = canonical, number(repo["stargazers_count"])
        name, stars = projects[key]
        state = row["state"]
        info = row["pull_request"]
        _require(state in ("open", "closed") and isinstance(info, dict))
        if state == "closed" and "merged_at" not in info:
            # Older search responses may omit merged_at. Closed alone is ambiguous.
            info = client.get(f"repos/{name}/pulls/{num}")
            _require(info["number"] == num and info["user"]["login"].casefold() == login.casefold()
                     and _public_name(info["base"]["repo"]).casefold() == key
                     and "merged_at" in info and info["state"] in ("open", "closed"))
            state = info["state"]
            if state == "closed" and not info["merged_at"]:
                details[(name, num)] = info
        if info.get("merged_at"):
            _require(state == "closed")
            state = "merged"
        pulls.append(dict(repo=name, number=num, title=clean(row["title"]), state=state,
                          url=f"https://github.com/{name}/pull/{num}", stars=stars, languages=[]))
    return pulls, details


def _sample_languages(client, pulls):
    # Complete all required statistics before spending requests on optional details.
    closed_files = {}
    for pull in pulls[:_LANGUAGE_PRS]:
        try:
            rows = client.get(f"repos/{pull['repo']}/pulls/{pull['number']}/files", per_page=100)
            _require(isinstance(rows, list))
            if pull["state"] == "closed":
                closed_files[(pull["repo"], pull["number"])] = rows
            names = set()
            for row in rows:
                _, dot, ext = row["filename"].rpartition(".")
                if dot and ext.lower() in _LANGUAGES:
                    names.add(_LANGUAGES[ext.lower()])
            pull["languages"] = sorted(names)
        except Problem as exc:
            if str(exc).endswith((" HTTP 403", " HTTP 429")):
                break
        except (KeyError, TypeError, AttributeError):
            continue
    return closed_files


def collect(username: str, token: str = "") -> dict:
    """Return public profile data, including all indexed default-branch commits.

    Repositories exclude forks. PRs and issues exclude the user's own repositories.
    Closed PRs with a verified, credited upstream patch also carry adopted_sha.
    Languages sample the first 100 changed filenames of up to 12 newest PRs.
    An empty language list can mean unsampled, inaccessible or unrecognized files.
    """
    if not isinstance(username, str) or not _LOGIN.fullmatch(username):
        raise Problem("Expected a GitHub login, without an @ sign or URL.")
    client = _Client(token)
    try:
        profile = client.get(f"users/{username}")
        login = profile["login"]
        _require(login.casefold() == username.casefold() and _LOGIN.fullmatch(login)
                 and profile.get("type", "User") == "User")
        display_name = clean(profile.get("name") or "") or login
        created_at = profile["created_at"]
        _require(datetime.fromisoformat(created_at.replace("Z", "+00:00")).tzinfo is not None)
        repos = _repositories(client, login)
        author = f"author:{login} is:public"
        external = f"{author} -user:{login}"
        by_repo = _commits(client, login, author)
        issues, _ = client.search_page("issues", external + " is:issue", size=1)
        prs, details = _pulls(client, login, external + " is:pr")
        files = _sample_languages(client, prs)
        adoptions = _Adoptions(client.get, profile)
        for pull in prs:
            key = (pull["repo"], pull["number"])
            adoptions.check(pull, details.get(key), files.get(key))
        return dict(login=login, display_name=display_name, created_at=created_at, repos=repos,
                    commits=sum(by_repo.values()), by_repo=by_repo, issues=issues, prs=prs)
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise Problem("GitHub returned invalid public profile data.") from exc
