# Local development

[Back to README](../README.md) · [简体中文](development.zh-CN.md) · [User guide](guide.md)

## Local preview and testing

Run from the source directory with Python 3.11 or newer. The HTML preview embeds the images and needs no web server.

```sh
python -m profile_cards --demo --preview-html preview.html
python -m profile_cards --github-username octocat --preview-html preview.html
python -m profile_cards --github-username YOUR_LOGIN --steam-account YOUR_STEAM_ID --steam-mode items --steam-items 123456789,987654321 --no-game-icons
python -m profile_cards --demo --write --output-dir out
python -m unittest discover -s tests -v
python tools/bundle.py
```

The CLI prints a summary by default. `--write` updates local files only. Use the optional `GH_TOKEN` environment variable for authenticated GitHub reads. Keep API credentials out of commands and source files. The tests and the demo need no network access.

## Distributing the Action

`python tools/bundle.py` builds `dist/profile-cards-starter.zip`. Once the project is published, `python tools/bundle.py --pin OWNER/REPOSITORY COMMIT_SHA` also generates `dist/profile-cards.yml`. Supply the full 40-character commit SHA. A user can install just this workflow under `.github/workflows/` in their profile repository. Review the referenced revision before granting it write access or secrets.
