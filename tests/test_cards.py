"""Cross-check rendered files and exercise the CLI without any network access."""
import io
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from profile_cards import __main__ as cli, demo, render
from profile_cards.common import Problem


class CardTests(unittest.TestCase):
    def setUp(self):
        self.gh, self.sid, self.workshop, self.items = demo.sample()

    def draw(self):
        stats = render.totals(self.gh)
        body, files = render.render(self.sid, "2026-03-05", self.gh, stats,
                                    self.workshop, self.items)
        self.assertEqual(set(re.findall(r'src="\./profile/cards/([\w-]+\.svg)"', body)), set(files))
        self.assertEqual(body.count("<details>"), body.count("</details>"))
        for name, svg in files.items():
            root = ET.fromstring(svg)
            self.assertIsNotNone(root[0].text, name)
            ids = [el.get("id") for el in root.iter() if el.get("id")]
            self.assertEqual(len(ids), len(set(ids)), name)
            self.assertTrue(set(re.findall(r"url\(#(.*?)\)", svg)).issubset(ids))
        return body, files

    def test_three_columns_and_rankings(self):
        stats = render.totals(self.gh)
        self.assertEqual((3, 2, 2442), (stats["merged"], stats["merged_projects"],
                                        stats["merged_project_stars"]))
        body, files = self.draw()
        self.assertIn('viewBox="0 0 1056 250"', files["overview.svg"])
        self.assertEqual(body.count("/sharedfiles/filedetails/"), len(self.items))
        self.assertEqual(body.split("more-items.svg")[0].count("/sharedfiles/filedetails/"), 5)
        self.assertIn("More Workshop items · 2", files["more-items.svg"])
        self.assertIn('href="https://github.com/demo-lab/paper/pull/18"', body)
        self.assertIn("7,340", files["item-1.svg"])
        self.assertEqual(self.draw(), (body, files))

    def test_only_complete_evidence_on_closed_prs_changes_the_display(self):
        for pr in self.gh["prs"]:
            pr["adopted_sha"] = "a" * 40 if pr["state"] != "closed" else "a" * 39
        stats = render.totals(self.gh)
        self.assertEqual((3, 2, 1, 0), tuple(stats[k] for k in ("merged", "open", "closed", "adopted")))
        self.assertEqual((2, 2442), (stats["accepted_projects"], stats["accepted_project_stars"]))
        body, files = self.draw()
        self.assertNotIn("/commit/", body)
        self.assertIn("PRs across 4 projects", files["overview.svg"])
        self.assertIn("3 merged · 2 open", files["pulls.svg"])
        self.assertIn("Closed", files["closed-1.svg"])

    def test_adoption_is_separate_from_merges_and_links_both_sources(self):
        prs = self.gh["prs"]
        # A second contribution to an already counted repository, plus a new one.
        prs[-1].update(repo="Demo-Lab/trails", adopted_sha="a" * 40)
        prs.append(dict(prs[-1], repo="demo-lab/sky", number=24, stars=3000,
                        url="https://github.com/demo-lab/sky/pull/24", adopted_sha="b" * 40))
        stats = render.totals(self.gh)
        self.assertEqual((3, 2, 2, 2), tuple(stats[k] for k in ("merged", "open", "closed", "adopted")))
        self.assertEqual((2, 2442), (stats["merged_projects"], stats["merged_project_stars"]))
        self.assertEqual((3, 5442), (stats["accepted_projects"], stats["accepted_project_stars"]))
        body, files = self.draw()
        self.assertIn("PRs · 5 projects · 2 adopted", files["overview.svg"])
        self.assertIn("Repo stars 5,442", files["overview.svg"])
        self.assertIn("3 merged · 2 adopted · 2 open", files["pulls.svg"])
        self.assertIn("5,442 project stars", files["pr-note.svg"])
        self.assertIn("Adopted", files["adopted-1.svg"])
        self.assertIn("Commit", files["adopted-1-commit.svg"])
        for pr in prs[-2:]:
            self.assertEqual(pr["state"], "closed")
            self.assertIn(f'href="{pr["url"]}"', body)
            self.assertIn(f'href="https://github.com/{pr["repo"]}/commit/{pr["adopted_sha"]}"', body)
        self.assertEqual(body.count("/commit/"), 2)
        self.assertNotIn("closed-1.svg", files)

    def test_adoption_links_fit_the_visible_and_expanded_columns(self):
        prs = self.gh["prs"]
        prs.extend(dict(prs[0], number=n, url=f"https://github.com/demo-lab/trails/pull/{n}")
                   for n in (47, 48, 49))
        for n in (1, 2):
            prs.append(dict(prs[0], state="closed", repo="demo-lab/tiny", number=n, stars=1,
                            url=f"https://github.com/demo-lab/tiny/pull/{n}", adopted_sha=str(n) * 40))
        for steam, primary_width in ((True, 31), (False, 46.5)):
            with self.subTest(steam=steam):
                if not steam:
                    self.sid, self.workshop, self.items = "", {}, {}
                body, files = self.draw()
                visible, expanded = body.split("more-prs.svg")
                self.assertIn("adopted-1-commit.svg", visible)
                self.assertIn("adopted-2-commit.svg", expanded)
                for index, width in ((1, primary_width), (2, 46.5)):
                    prefix = f"adopted-{index}"
                    sizes = re.findall(fr'/{prefix}(?:-commit)?\.svg" width="([\d.]+)%"', body)
                    self.assertEqual(list(map(float, sizes)), [width * .75, width * .25])
                    left, right = [ET.fromstring(files[prefix + end]) for end in (".svg", "-commit.svg")]
                    self.assertEqual(left.get("height"), right.get("height"))
                    self.assertEqual(int(left.get("width")), 3 * int(right.get("width")))

    def test_github_only_and_no_activity(self):
        self.sid, self.workshop, self.items = "", {}, {}
        self.gh.update(display_name="", by_repo={}, prs=[], commits=0, repos={}, issues=0)
        body, files = self.draw()
        self.assertIn('viewBox="0 0 704 250"', files["overview.svg"])
        self.assertIn("sky-example", files["overview.svg"])
        self.assertIn('width="46.5%"', body)
        self.assertNotIn("steam", body.lower())
        self.assertNotIn("rank.svg", files)
        self.assertEqual(body.count("<details>"), 1)

    def test_labels_are_text_and_names_are_dynamic(self):
        payload = '中文 & "><script>alert(1)</script>'
        self.gh.update(display_name=payload, login="someone")
        self.gh["prs"][0]["title"] = payload
        for item in self.items.values():
            item.update(title=payload, active=0, game=42)
        self.workshop["active"] = 0
        body, files = self.draw()
        self.assertIn('href="https://github.com/someone"', body)
        self.assertNotIn("<script>", body + "".join(files.values()))
        self.assertIn("&lt;script&gt;", body)
        self.assertIn("Steam App 42", files["item-1.svg"])


class CommandTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "profile-root"
        self.gh, self.sid, self.workshop, self.items = demo.sample()
        self.env = patch.dict(os.environ, {"GITHUB_REPOSITORY_OWNER": "sky-example"}, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.out = io.StringIO()
        for target in ("sys.stdout", "sys.stderr"):
            stream = patch(target, self.out)
            stream.start()
            self.addCleanup(stream.stop)
        network = patch("urllib.request.OpenerDirector.open", side_effect=AssertionError("network"))
        network.start()
        self.addCleanup(network.stop)

    def run_args(self, *args):
        return cli.main(["--output-dir", str(self.root), *args])

    def test_standalone_preview(self):
        html = self.root.parent / "demo.html"
        self.assertEqual(self.run_args("--demo", "--preview-html", str(html)), 0)
        self.assertFalse(self.root.exists())
        page = html.read_text("utf-8")
        self.assertIn("data:image/svg+xml;base64,", page)
        self.assertIn("<details open>", page)
        self.assertNotIn('href="https:', page)
        self.assertNotIn('src="./', page)

    def test_omit_steam(self):
        with patch.object(cli.github, "collect", return_value=self.gh) as gh, \
                patch.object(cli.steam_id, "resolve") as resolve:
            self.assertEqual(self.run_args(), 0)
            gh.assert_called_once_with("sky-example", "")
            resolve.assert_not_called()
        self.assertFalse(self.root.exists())
        self.assertNotIn("Steam Workshop", self.out.getvalue())

    def test_summary_and_history_keep_adopted_in_closed(self):
        self.gh["prs"][-1]["adopted_sha"] = "f" * 40
        with patch.object(cli.github, "collect", return_value=self.gh):
            self.assertEqual(self.run_args("--write"), 0)
        history = json.loads((self.root / "profile/history.json").read_text("utf-8"))
        stats = next(iter(history.values()))["github"]
        self.assertEqual((1, 1, 3), (stats["adopted"], stats["closed"], stats["merged"]))
        self.assertEqual(stats["accepted_project_stars"], 2442)
        self.assertIn("1 closed (1 adopted)", self.out.getvalue())
        self.assertIn("Projects with merged or adopted PRs", self.out.getvalue())

    def test_public_mode_does_not_use_a_key(self):
        os.environ.update(STEAM_API_KEY="never-use-me", PROFILE_STEAM_ACCOUNT=self.sid,
                          PROFILE_GAME_ICONS="false")
        with patch.object(cli.github, "collect", return_value=self.gh), \
                patch.object(cli.steam, "collect", return_value=(self.workshop, self.items)) as fetch:
            self.assertEqual(self.run_args("--write"), 0)
            fetch.assert_called_once_with(self.sid, "public", key="", item_ids="")
        self.assertNotIn("never-use-me", self.out.getvalue())
        self.assertIn("<!-- generated by profile-cards -->", (self.root/"README.md").read_text("utf-8"))
        history = json.loads((self.root/"profile/history.json").read_text("utf-8"))
        self.assertEqual(next(iter(history.values()))["steam"], self.workshop)
        self.assertNotIn("never-use-me", json.dumps(history))

    def test_failed_workshop_cannot_replace_previous_files(self):
        self.assertEqual(self.run_args("--demo", "--write"), 0)
        def snapshot():
            return {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        before = snapshot()
        with patch.object(cli.github, "collect", return_value=self.gh), \
                patch.object(cli.steam, "collect", side_effect=Problem("No public data")):
            self.assertEqual(self.run_args("--steam-account", self.sid, "--write"), 1)
        self.assertEqual(before, snapshot())

    def test_missing_settings_fail_before_network(self):
        for options in (["--steam-account", self.sid, "--steam-mode", "api"],
                        ["--steam-mode", "items"], ["--github-username", ""]):
            with self.subTest(options=options):
                self.assertEqual(self.run_args("--write", *options), 1)
                self.assertFalse(self.root.exists())
