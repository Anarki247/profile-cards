"""Public GitHub REST fixtures. No credentials, network or disk writes."""

from copy import deepcopy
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

    def adoption_fixture(self):
        self.profile["id"] = 42
        me = {"login": "OWNER", "id": 42}
        path = "/repos/" + PROJECT
        changes = [dict(filename=filename, sha=char * 40, status="modified",
                        additions=1, deletions=1, patch="@@ -1 +1 @@\n-old\n+" + char)
                   for filename, char in (("main.go", "a"), ("test.go", "b"))]
        self.project["default_branch"] = "main"
        pr = dict(number=1, user=me, base={"repo": self.project, "ref": "main"}, head={"sha": "c" * 40},
                  state="closed", merged_at=None, changed_files=2, created_at=CREATED,
                  closed_at="2018-02-05T10:00:30Z")
        credited = dict(commit(1), author=me, parents=[{"sha": "d" * 40}],
                        commit={"committer": {"date": "2018-02-05T10:00:00Z"}})
        upstream = dict(credited, files=deepcopy(changes[::-1]))
        commit_path = path + "/commits/" + credited["sha"]
        responses = {path + "/commits": [credited], commit_path: upstream,
                     commit_path + "/pulls": [dict(merged_at=pr["closed_at"], user={"id": 101})],
                     path + "/contributors": [dict(me, contributions=1)],
                     path + "/pulls/1": pr, path + "/pulls/1/files": changes}
        original = self.respond

        def mocked(url, label, *, headers):
            parsed = urlsplit(url)
            if parsed.path in responses:
                if parsed.path.endswith("/commits"):
                    self.assertEqual(parse_qs(parsed.query), {"author": ["Owner"], "per_page": ["100"]})
                if parsed.path.endswith("/contributors") and parse_qs(parsed.query)["page"] == ["1"]:
                    return [{"id": 300 + i, "contributions": 2} for i in range(100)]
                self.calls.append((parsed.path, headers.get("Authorization")))
                result = responses[parsed.path]
                if isinstance(result, Problem):
                    raise result
                return result
            return original(url, label, headers=headers)

        github.fetch.side_effect = mocked
        return pr, changes, credited, upstream, responses

    def test_closed_pr_with_complete_credited_patch_on_default_branch(self):
        pr, _, credited, _, _ = self.adoption_fixture()
        rows = github.collect("Owner")["prs"]
        self.assertNotEqual(pr["head"]["sha"], credited["sha"])
        self.assertEqual(rows[-1]["adopted_sha"], credited["sha"])
        self.assertEqual(rows[-1]["state"], "closed")
        self.assertEqual(rows[-1]["languages"], ["Go"])
        self.assertTrue(all("adopted_sha" not in row for row in rows[:-1]))
        self.assertEqual(sum(p.endswith("/1/files") for p, _ in self.calls), 1)

    def test_original_sha_backport_and_merged_resubmission(self):
        pr, _, credited, _, responses = self.adoption_fixture()
        pr["head"]["sha"] = credited["sha"]
        credited["commit"]["committer"]["date"] = "2018-01-10T00:00:00Z"
        self.assertEqual(github.collect("Owner")["prs"][-1]["adopted_sha"], credited["sha"])
        with patch.dict(pr["base"], ref="release"):
            self.assertNotIn("adopted_sha", github.collect("Owner")["prs"][-1])
        related = "/repos/" + PROJECT + "/commits/" + credited["sha"] + "/pulls"
        responses[related][0]["user"] = pr["user"]
        self.assertNotIn("adopted_sha", github.collect("Owner")["prs"][-1])

    def test_check_nearest_commit_first_in_a_busy_project(self):
        _, _, credited, _, responses = self.adoption_fixture()
        others = [dict(credited, sha=f"{i:040x}", commit={"committer": {"date": "2018-06-01T10:00:00Z"}})
                  for i in range(2, 60)]
        responses["/repos/" + PROJECT + "/commits"] = others + [credited]
        self.assertEqual(github.collect("Owner")["prs"][-1]["adopted_sha"], credited["sha"])

    def test_no_adoption_on_partial_uncredited_or_incomplete_changes(self):
        pr, changes, credited, upstream, responses = self.adoption_fixture()
        for obj, override in [
            (credited, {"author": None}), (credited, {"parents": [{}, {}]}),
            (upstream, {"author": {"login": "Owner", "id": 999}}),
            (upstream, {"sha": "f" * 40}), (pr, {"changed_files": 3}),
            (pr, {"merged_at": CREATED}), (pr, {"created_at": "2020-01-01T00:00:00Z"}),
            (upstream, {"files": changes[:1]}), (upstream, {"files": changes * 2}),
            (upstream, {"files": changes + [dict(changes[0], filename="extra.go")]}),
            (changes[0], {"sha": "e" * 40}), (changes[0], {"filename": "different.go"}),
            (changes[0], {"status": "added"}), (changes[0], {"patch": None}),
            (changes[0], {"patch": "@@ -1 +1 @@\n-old\n+a "}),
            (changes[0], {"additions": 2}),
            (responses, {"/repos/" + PROJECT + "/commits": []}),
            (responses, {"/repos/" + PROJECT + "/commits": Problem("HTTP 429")}),
            (responses, {"/repos/" + PROJECT + "/contributors": []}),
            (responses, {"/repos/" + PROJECT + "/contributors": [dict(id=42, contributions=0)]}),
        ]:
            with self.subTest(change=str(override)[:70]), patch.dict(obj, override):
                self.assertNotIn("adopted_sha", github.collect("Owner")["prs"][-1])
        del changes[0]["patch"], upstream["files"][1]["patch"]
        self.assertNotIn("adopted_sha", github.collect("Owner")["prs"][-1])

    def test_repeated_submissions_cannot_count_one_commit_twice(self):
        pr, changes, _, _, responses = self.adoption_fixture()
        self.prs.append(pull(4, "closed"))
        path = "/repos/" + PROJECT + "/pulls/4"
        responses[path] = dict(pr, number=4)
        responses[path + "/files"] = changes
        rows = github.collect("Owner")["prs"]
        self.assertEqual(sum("adopted_sha" in row for row in rows), 1)
        self.assertEqual(sum(p == "/repos/" + PROJECT + "/commits" for p, _ in self.calls), 1)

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
