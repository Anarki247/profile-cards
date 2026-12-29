"""Package an installable copy without a profile README, credentials or personal data."""
import argparse
from pathlib import Path
import re
from zipfile import ZipFile, ZIP_DEFLATED


ROOT = Path(__file__).resolve().parents[1]


def bundle(target):
    target.parent.mkdir(parents=True, exist_ok=True)
    files = {"action.yml": ROOT / "action.yml",
             ".github/workflows/profile-cards.yml": ROOT / "examples/daily.yml",
             "profile_cards/LICENSE": ROOT / "LICENSE",
             "profile_cards/THIRD_PARTY.md": ROOT / "THIRD_PARTY.md"}
    for module in (ROOT / "profile_cards").glob("*.py"):
        files[module.relative_to(ROOT).as_posix()] = module
    with ZipFile(target, "w", compression=ZIP_DEFLATED) as archive:
        for name, path in sorted(files.items()):
            archive.write(path, name)
    print(target)


def pinned_workflow(repository, ref, path):
    """After publishing the Action, a single workflow file can replace the local copy."""
    if not re.fullmatch(r"[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("Expected OWNER/REPO")
    if not re.fullmatch("[a-fA-F0-9]{40}", ref):
        raise ValueError("Use a full 40-character commit SHA")
    workflow = (ROOT / "examples/daily.yml").read_text("utf-8")
    workflow = workflow.replace("# Put action.yml and profile_cards/ at the repository root for the local action.\n", "")
    workflow = workflow.replace("The local action is executable code. Always load it", "Always load the profile")
    path.write_text(workflow.replace("uses: ./\n", f"uses: {repository}@{ref}\n"), encoding="utf-8")
    print(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    parser.add_argument("--pin", nargs=2, metavar=("OWNER/REPO", "COMMIT_SHA"),
                        help="Also generate a single-file workflow for a published commit")
    args = parser.parse_args()
    bundle(args.out / "profile-cards-starter.zip")
    if args.pin:
        pinned_workflow(*args.pin, args.out / "profile-cards.yml")
