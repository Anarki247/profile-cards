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
