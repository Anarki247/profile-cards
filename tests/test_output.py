from contextlib import contextmanager
import json
from pathlib import Path
import stat
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from profile_cards.common import Problem
from profile_cards.output import BEGIN, END, prepare


DAY = "2026-04-05"
SVG = '<svg xmlns="http://www.w3.org/2000/svg"><title>Card</title></svg>'
IMAGE = '<img src="./profile/cards/main.svg" alt="Card">'


class OutputTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / "repo"
        self.readme = self.root / "README.md"
        self.history = self.root / "profile/history.json"
        self.cards = self.root / "profile/cards"

    def plan(self, day=DAY, value=1, body=IMAGE, assets=None):
        return prepare(self.root, day, {"count": value}, body,
                       {"main.svg": SVG} if assets is None else assets)

    def files(self):
        return {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}

    def test_preview_creates_nothing_and_freezes_inputs(self):
        snapshot, assets = {"nested": [1]}, {"main.svg": SVG}
        write = prepare(self.root, DAY, snapshot, IMAGE, assets)
        snapshot["nested"].append(2)
        assets.clear()
        self.assertFalse(self.root.exists())
        write()
        self.assertEqual(self.readme.read_bytes(), f"{BEGIN}\n{IMAGE}\n{END}\n".encode())
        self.assertEqual((self.cards / "main.svg").read_text("utf-8"), SVG)
        self.assertEqual(json.loads(self.history.read_bytes()), {DAY: {"nested": [1]}})
        before = self.files()
        self.plan(value=4)
        self.assertEqual(self.files(), before)

    def test_append_preserves_original_and_same_day_overwrites(self):
        self.root.mkdir()
        original = b"\xef\xbb\xbf# My README  \r\n\r\ntext with spaces  "
        self.readme.write_bytes(original)
        self.plan()()
        self.plan(value=3)()
        self.plan(day="2026-04-06", value=6)()
        self.assertEqual(self.readme.read_bytes(), original +
                         f"\r\n\r\n{BEGIN}\r\n{IMAGE}\r\n{END}\r\n".encode())
        self.assertEqual(json.loads(self.history.read_bytes()),
                         {DAY: {"count": 3}, "2026-04-06": {"count": 6}})

    def test_removes_only_old_generated_references(self):
        self.cards.mkdir(parents=True)
        for name in ("old.svg", "unused.svg", "shared.svg", "md.svg", "keep.txt"):
            (self.cards / name).write_text(SVG, encoding="utf-8")
        self.history.parent.joinpath("outside.svg").write_text(SVG, encoding="utf-8")
        before = "Intro\n![shared](profile/cards/shared.svg)\n"
        after = "\nFooter\n\n"
        old = ('<img src="./profile/cards/old.svg">\n'
               '<img src="./profile/cards/../outside.svg">\n'
               '<img src="./profile/cards/keep.txt">\n'
               "![shared](profile/cards/shared.svg)\n![old](./profile/cards/md.svg)")
        self.readme.write_bytes(f"{before}{BEGIN}\n{old}\n{END}{after}".encode())
        self.plan()()
        self.assertEqual(self.readme.read_bytes(), f"{before}{BEGIN}\n{IMAGE}\n{END}{after}".encode())
        self.assertEqual({p.name for p in self.cards.iterdir()},
                         {"main.svg", "shared.svg", "unused.svg", "keep.txt"})
        self.assertTrue((self.history.parent / "outside.svg").is_file())

    def test_bad_markers_and_invalid_history_leave_everything_intact(self):
        self.plan()()
        for text in (BEGIN, END, END + BEGIN, BEGIN + BEGIN + END,
                     BEGIN + END + BEGIN + END, "<!-- profile:daily:broken -->"):
            with self.subTest(text=text):
                self.readme.write_text(text, encoding="utf-8")
                before = self.files()
                with self.assertRaises(Problem):
                    self.plan()
                self.assertEqual(self.files(), before)
        self.readme.write_text("Unmanaged\n", encoding="utf-8")
        for invalid in ("{", "[]", '{"bad-date": {}}'):
            self.history.write_text(invalid, encoding="utf-8")
            with self.assertRaises(Problem):
                self.plan()
            self.assertEqual(self.history.read_text("utf-8"), invalid)

    def test_invalid_output_is_rejected_in_preview(self):
        for name in ("../x.svg", r"..\x.svg", "/x.svg", "a/b.svg", "x.txt", "CON.svg", "a:b.svg"):
            with self.subTest(name=name), self.assertRaises(Problem):
                self.plan(assets={name: SVG})
        for kwargs in ({"assets": {"x.svg": SVG, "X.svg": SVG}}, {"assets": {"x.svg": "<svg>"}},
                       {"assets": {"x.svg": "<html/>"}}, {"day": "2026-02-29"},
                       {"value": float("nan")}, {"body": END}):
            with self.subTest(kwargs=kwargs), self.assertRaises(Problem):
                self.plan(**kwargs)
        self.assertFalse(self.root.exists())

    def test_conflicting_file_and_concurrent_edit(self):
        self.cards.mkdir(parents=True)
        path = self.cards / "main.svg"
        path.write_text("User artwork", encoding="utf-8")
        with self.assertRaises(Problem):
            self.plan()
        self.assertEqual(path.read_text("utf-8"), "User artwork")
        path.unlink()
        write = self.plan()
        self.readme.write_text("A newer edit", encoding="utf-8")
        with self.assertRaises(Problem):
            write()
        self.assertEqual(self.files(), {self.readme: b"A newer edit"})

    def test_staging_error_keeps_original_files(self):
        self.plan()()
        before = self.files()
        write = self.plan(value=3, body="Updated\n" + IMAGE)
        with patch("profile_cards.output.NamedTemporaryFile", side_effect=OSError):
            with self.assertRaises(Problem):
                write()
        self.assertEqual(self.files(), before)

    @contextmanager
    def link(self, path, target, *, directory=False):
        try:
            path.symlink_to(target, target_is_directory=directory)
        except (NotImplementedError, OSError):
            # Windows CI can lack symlink creation privileges. Simulate the same
            # lstat result, including the junction case of a directory reparse point.
            real = Path.lstat

            def inspect(entry):
                if entry != path:
                    return real(entry)
                if directory:
                    return SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=0x400)
                return SimpleNamespace(st_mode=stat.S_IFLNK)

            with patch.object(Path, "lstat", inspect):
                yield
        else:
            try:
                yield
            finally:
                path.unlink()

    def test_reject_directory_symlink_added_after_preview(self):
        write = self.plan()
        other = self.root.parent / "outside"
        other.mkdir()
        self.root.mkdir()
        with self.link(self.history.parent, other, directory=True):
            with self.assertRaises(Problem):
                write()
            with self.assertRaises(Problem):
                self.plan()
        self.assertEqual(list(other.iterdir()), [])
        self.assertFalse(self.readme.exists())

    def test_reject_file_symlinks_including_dangling_targets(self):
        self.cards.mkdir(parents=True)
        target = self.root.parent / "outside"
        for path in (self.readme, self.history, self.cards / "main.svg"):
            with self.link(path, target), self.assertRaises(Problem):
                self.plan()
            self.assertFalse(target.exists())


if __name__ == "__main__":
    unittest.main()
