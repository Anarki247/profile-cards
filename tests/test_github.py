"""Public GitHub REST fixtures. No credentials, network or disk writes."""

from datetime import date
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from profile_cards import github
from profile_cards.common import Problem


USER = {"login": "Owner"}
PROJECT = "Upstream/project"
CREATED = "2018-02-03T04:05:06Z"


def repository(name, stars=0, ident=1, **flags):
    return dict(full_name=name, stargazers_count=stars, id=ident,
                private=flags.get("private", False), fork=flags.get("fork", False))


def pull(num, state="open", name=PROJECT):
    return dict(number=num, title="  One\nchange  ", user=USER,
                state="closed" if state == "merged" else state,
                pull_request={"merged_at": CREATED if state == "merged" else None},
                repository_url="https://api.github.com/repos/" + name)


def commit(index, name=PROJECT):
    return dict(author=USER, committer={"login": "Maintainer"}, sha=f"{index:040x}",
                commit={"committer": {"date": f"{1980 + index % 40}-06-01T12:00:00Z"}},
                repository=repository(name))


class CollectorTests(unittest.TestCase):
    def setUp(self):
        self.profile = dict(USER, name="  Display\nName ", created_at=CREATED)
        self.repos = [repository("Owner/primary", 3), repository("Owner/fork", 5, 2, fork=True),
                      repository("Owner/private", 7, 3, private=True)]
        self.project = repository(PROJECT, 11)
        self.commits = [commit(1), commit(2), commit(3, "Owner/primary")]
        self.prs = [pull(3), pull(2, "merged"), pull(1, "closed")]
        self.calls = []
        self.files_error = None
        self.search_error = None
        self.incomplete = False
        self.issue_count = 4
        self.detail = dict(number=2, user=USER, base={"repo": self.project},
                           state="closed", merged_at=CREATED)
        mock = patch.object(github, "fetch", side_effect=self.respond)
        self.addCleanup(mock.stop)
        mock.start()

    def respond(self, url, label, *, headers):
        parsed = urlsplit(url)
        self.assertEqual((parsed.scheme, parsed.netloc), ("https", "api.github.com"))
        self.assertNotIn("test-token", url + label)
        path = parsed.path
        self.calls.append((path, headers.get("Authorization")))
        params = {k: v[0] for k, v in parse_qs(parsed.query).items()}
        page, size = int(params.get("page", 1)), int(params.get("per_page", 100))
        start = (page - 1) * size
        if path.casefold() == "/users/owner":
            return self.profile
        if path == "/users/Owner/repos":
            self.assertEqual(params["type"], "owner")
            return self.repos[start:start+size]
        if path.startswith("/search/"):
            if self.search_error and "Authorization" in headers:
                raise Problem(label + self.search_error)
            words = params["q"].split()
            self.assertIn("author:Owner", words)
            self.assertIn("is:public", words)
            if path == "/search/commits":
                rows = self.commits
                self.assertNotIn("-user:Owner", words)
                for term in words:
                    if term.startswith("committer-date:"):
                        lo, hi = map(date.fromisoformat, term.split(":")[1].split(".."))
                        rows = [r for r in rows if lo <= date.fromisoformat(
                            r["commit"]["committer"]["date"][:10]) <= hi]
            else:
                self.assertEqual(path, "/search/issues")
                self.assertIn("-user:Owner", words)
                if "is:issue" in words:
                    self.assertEqual(size, 1)
                    rows = [{}] * self.issue_count
                else:
                    self.assertIn("is:pr", words)
                    rows = self.prs
            return dict(total_count=len(rows), items=rows[start:start+size],
                        incomplete_results=self.incomplete)
        if path == "/repos/" + PROJECT:
            return self.project
        if path == f"/repos/{PROJECT}/pulls/2":
            return self.detail
        if path.startswith(f"/repos/{PROJECT}/pulls/") and path.endswith("/files"):
            if self.files_error:
                raise Problem(label + self.files_error)
            return [{"filename": f} for f in ("main.go", "test.GO", "ui.tsx", "README.md")]
        self.fail("Unexpected REST path " + path)

    def test_public_statistics_and_one_lookup_per_upstream(self):
        data = github.collect("owner", "test-token")
        self.assertEqual(data["login"], "Owner")
        self.assertEqual(data["display_name"], "Display Name")
        self.assertEqual(data["created_at"], CREATED)
        self.assertEqual(data["repos"], {"Owner/primary": 3})
        self.assertEqual(data["commits"], 3)
        self.assertEqual(data["by_repo"], {PROJECT: 2, "Owner/primary": 1})
        self.assertEqual(data["issues"], 4)
        self.assertEqual([r["state"] for r in data["prs"]], ["open", "merged", "closed"])
        self.assertEqual(data["prs"][1], dict(repo=PROJECT, number=2, state="merged",
                         url=f"https://github.com/{PROJECT}/pull/2", title="One change",
                         stars=11, languages=["Go", "TypeScript"]))
        self.assertEqual(sum(path == "/repos/" + PROJECT for path, _ in self.calls), 1)
        self.assertTrue(all(auth == "Bearer test-token" for _, auth in self.calls))

    def test_empty_account_and_no_token(self):
        self.profile["name"] = None
        self.repos, self.prs, self.commits, self.issue_count = [], [], [], 0
        self.assertEqual(github.collect("Owner"), dict(login="Owner", display_name="Owner",
                         created_at=CREATED, repos={}, commits=0, by_repo={}, issues=0, prs=[]))
        self.assertTrue(all(auth is None for _, auth in self.calls))

    def test_multiple_pages_and_partitioned_commit_search(self):
        self.repos = [repository(f"Owner/r{i}", ident=i+1) for i in range(103)]
        self.commits = [commit(i) for i in range(1001)]
        self.prs = [pull(i) for i in range(105, 0, -1)]
        data = github.collect("Owner")
        self.assertEqual(len(data["repos"]), 103)
        self.assertEqual(data["by_repo"], {PROJECT: 1001})
        self.assertEqual(len(data["prs"]), 105)
        self.assertEqual(len([p for p in data["prs"] if p["languages"]]), 12)
        self.assertEqual(sum(path.endswith("/files") for path, _ in self.calls), 12)

    def test_ambiguous_closed_search_result_requires_detail(self):
        self.prs[1]["pull_request"].clear()
        self.assertEqual(github.collect("Owner")["prs"][1]["state"], "merged")
        self.detail["user"] = {"login": "Elsewhere"}
        with self.assertRaises(Problem):
            github.collect("Owner")

    def test_anonymous_fallback_for_restricted_installation(self):
        self.search_error = " HTTP 403"
        self.assertEqual(github.collect("Owner", "test-token")["commits"], 3)
        self.assertIn(("/search/commits", None), self.calls)

    def test_optional_rate_limit_keeps_all_prs_and_stops_sampling(self):
        self.files_error = " HTTP 429"
        data = github.collect("Owner")
        self.assertEqual(len(data["prs"]), 3)
        self.assertEqual(data["prs"][1]["state"], "merged")
        self.assertFalse(any(r["languages"] for r in data["prs"]))
        self.assertEqual(sum(path.endswith("/files") for path, _ in self.calls), 1)

    def test_required_rate_limit_and_incomplete_search_abort(self):
        self.search_error = " HTTP 429"
        with self.assertRaisesRegex(Problem, "HTTP 429"):
            github.collect("Owner", "test-token")
        self.search_error, self.incomplete = None, True
        with self.assertRaises(Problem):
            github.collect("Owner")

    def test_reject_duplicate_or_unattributed_data(self):
        for rows in (self.commits, self.prs, self.repos):
            rows.append(rows[0])
            with self.assertRaises(Problem):
                github.collect("Owner")
            rows.pop()
        for row, key in ((self.commits[0], "author"), (self.prs[0], "user")):
            for identity in (None, {"login": "Other"}):
                with patch.dict(row, {key: identity}), self.assertRaises(Problem):
                    github.collect("Owner")

    def test_reject_private_external_or_self_owned_pr(self):
        for repo in (self.commits[0]["repository"], self.project):
            with patch.dict(repo, private=True), self.assertRaises(Problem):
                github.collect("Owner")
        self.prs = [pull(1, name="OWNER/primary")]
        with self.assertRaises(Problem):
            github.collect("Owner")

    def test_invalid_login_or_foreign_api_url(self):
        for username in ("", "@Owner", "Owner/repo", "Owner is:private", "a" * 40):
            with self.assertRaises(Problem):
                github.collect(username)
        self.assertEqual(self.calls, [])
        self.prs[0]["repository_url"] = "https://example.invalid/repos/Upstream/project"
        with self.assertRaises(Problem):
            github.collect("Owner", "test-token")
        self.profile["login"] = "SomeoneElse"
        with self.assertRaises(Problem):
            github.collect("Owner")


if __name__ == "__main__":
    unittest.main()
