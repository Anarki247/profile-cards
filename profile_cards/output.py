"""Prepare a read-only preview and a deferred, checked profile update."""

from collections.abc import Callable
from datetime import date
import json
from pathlib import Path
import re
import stat
from tempfile import NamedTemporaryFile
import xml.etree.ElementTree as ET

from .common import Problem


BEGIN = "<!-- profile:daily:start -->"
END = "<!-- profile:daily:end -->"
_MARKER = re.compile(r"<!--\s*profile:daily:")
_NAME = r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]*\.svg"
_HTML_IMG = re.compile(rf"""<img\b[^>]*?\s+src\s*=\s*["'](?:\./)?profile/cards/({_NAME})["']""")
_MD_IMG = re.compile(rf"!\[[^\]\n]*\]\((?:\./)?profile/cards/({_NAME})\)")


def _valid_name(name):
    return re.fullmatch(_NAME, name) and not re.fullmatch(
        r"(?i:con|prn|aux|nul|com\d|lpt\d)", name.partition(".")[0])


def _check(path, *, directory=False):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    valid = stat.S_ISDIR if directory else stat.S_ISREG
    if not valid(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise Problem("Expected ordinary directories and files without symbolic links or junctions.")
    return True


def _directories(cards):
    for path in reversed((cards, *cards.parents)):
        _check(path, directory=True)


def _read(path):
    return path.read_bytes() if _check(path) else None


def _section(original, body):
    if _MARKER.search(body):
        raise Problem("The generated section must not contain profile markers.")
    newline = "\r\n" if "\r\n" in original else "\n"
    content = body.replace("\r\n", "\n").strip("\n").replace("\n", newline)
    block = newline.join((BEGIN, content, END))
    if not _MARKER.search(original):
        gap = "" if not original else newline if original.endswith("\n") else newline * 2
        return original + gap + block + newline, ""
    if (len(_MARKER.findall(original)) != 2 or original.count(BEGIN) != 1
            or original.count(END) != 1 or original.index(BEGIN) > original.index(END)):
        raise Problem("Repair the profile:daily:start and profile:daily:end markers in README.md.")
    prefix, _, tail = original.partition(BEGIN)
    previous, _, suffix = tail.partition(END)
    return prefix + block + suffix, previous


def _history(raw, day, snapshot):
    history = {} if raw is None else json.loads(raw.decode("utf-8-sig"))
    if not isinstance(history, dict) or not isinstance(snapshot, dict):
        raise Problem("Expected a history object with daily snapshots.")
    history[day] = snapshot
    for key, row in history.items():
        if date.fromisoformat(key).isoformat() != key or not isinstance(row, dict):
            raise Problem("Expected YYYY-MM-DD keys and object values in profile history.")
    return (json.dumps(history, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()


def _commit(cards, before, updates, stale):
    staged = {}
    try:
        _directories(cards)
        if any(_read(path) != data for path, data in before.items()):
            raise Problem("Profile files changed after preview. Run the update again.")
        cards.mkdir(parents=True, exist_ok=True)
        # Stage on the destination filesystem. Replace cards before README, then
        # remove only obsolete images from the former generated section.
        for path, data in updates.items():
            if before[path] != data:
                with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
                    staged[path] = Path(temp.name)
                    temp.write(data)
        for path, temp in staged.items():
            temp.replace(path)
        for path in stale:
            path.unlink(missing_ok=True)
    finally:
        for temp in staged.values():
            temp.unlink(missing_ok=True)


def prepare(root: Path, day: str, snapshot: dict, body: str,
            assets: dict[str, str]) -> Callable[[], None]:
    """Validate and freeze the proposed files. Only the returned callable writes."""
    try:
        root = root.absolute()
        cards = root / "profile" / "cards"
        readme, history = root / "README.md", cards.parent / "history.json"
        _directories(cards)
        before = {readme: _read(readme), history: _read(history)}
        text, old = _section((before[readme] or b"").decode("utf-8"), body)
        previous = set(_HTML_IMG.findall(old)) | set(_MD_IMG.findall(old))
        updates = {}
        if len({name.casefold() for name in assets}) != len(assets):
            raise Problem("Card filenames must be distinct ignoring case.")
        for name, source in assets.items():
            if not _valid_name(name):
                raise Problem("Expected a plain .svg filename in profile/cards.")
            if ET.fromstring(source).tag not in ("svg", "{http://www.w3.org/2000/svg}svg"):
                raise Problem("Expected an SVG root element.")
            path = cards / name
            before[path] = _read(path)
            updates[path] = source.encode("utf-8")
            if name not in previous and before[path] not in (None, updates[path]):
                raise Problem("A card would overwrite an unrelated file in profile/cards.")
        stale = set()
        current = text.casefold()
        for name in previous - assets.keys():
            if _valid_name(name) and f"profile/cards/{name}".casefold() not in current:
                path = cards / name
                before[path] = _read(path)
                if before[path] is not None and path not in updates:
                    stale.add(path)
        updates[history] = _history(before[history], day, snapshot)
        updates[readme] = text.encode("utf-8")
    except (OSError, ValueError, TypeError, AttributeError, RecursionError, ET.ParseError) as exc:
        raise Problem("Invalid profile data or unreadable README, history or card files.") from exc

    def write():
        try:
            _commit(cards, before, updates, stale)
        except OSError as exc:
            raise Problem("Could not write the profile files.") from exc

    return write
