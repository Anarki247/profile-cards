<div align="center">
  <h1>Profile Cards</h1>
  <p><strong>English</strong> | <a href="README.zh-CN.md">简体中文</a></p>
  <p>Show your GitHub contributions and Steam Workshop creations in expandable cards that update daily.</p>
  <p>
    <a href="examples/daily.yml"><img src="docs/badges/actions.svg" alt="Daily updates with GitHub Actions"></a>
    <a href="docs/development.md"><img src="docs/badges/python.svg" alt="Python 3.11 or later"></a>
    <a href="LICENSE"><img src="docs/badges/license.svg" alt="MIT license"></a>
  </p>
  <p><a href="#quick-start"><strong>Add to my profile</strong></a> · <a href="#local-preview">Local preview</a> · <a href="docs/guide.md">User guide</a></p>
  <details>
    <summary><a id="demo"><img src="examples/overview.svg" width="93%" align="middle" alt="Click to expand the GitHub, external PR and Steam Workshop cards"></a></summary>
    <div>&emsp;<img src="examples/details.svg" width="93%" alt="Sample commits by repository, pull requests and the five most subscribed Workshop items"></div>
  </details>
  <sub>Click the cards to explore the sample data.</sub>
</div>

## Cards

| Card | At a glance | Expand to see |
| --- | --- | --- |
| **GitHub** | Public commits, repositories and stars | Commits by repository, personal projects and external issues |
| **External PRs** | Merged, adopted and open PRs, project stars | Original PRs and links to the commits that adopted your patches |
| **Steam Workshop** | Active and lifetime subscriptions, favorites and views | Your top five items and their games, with the rest one click away |

**Adopted** means a PR was closed but its complete patch landed in an upstream commit credited to you. Project stars count each repository with a merged or adopted PR once. Personal stars come from your own non-fork repositories. [How the counts work](docs/guide.md#what-gets-published)

## Quick start

### 1. Install the GitHub Actions workflow

Download the source and run this command from the project directory with Python 3.11 or later.

```sh
python tools/bundle.py
```

Extract `dist/profile-cards-starter.zip` into the root of your public `USERNAME/USERNAME` profile repository. Commit the files, including the hidden `.github` directory, to the default branch. [Manual installation](docs/guide.md#install-and-update) is also available.

### 2. Choose your accounts

The first two cards use the repository owner’s GitHub account by default. Skip to step 3 for a GitHub-only profile.

To add Steam, go to **Settings → Secrets and variables → Actions → Variables**. Create `PROFILE_STEAM_ACCOUNT` and enter your public Workshop URL or 17-digit SteamID64.

You can also edit the [workflow](examples/daily.yml) directly. Replace the first three inputs under `with` in the final step with your own values. Keep the remaining inputs in place.

```yaml
github-username: 'YOUR_GITHUB_LOGIN'
steam-account: 'https://steamcommunity.com/id/YOUR_CUSTOM_URL/'
steam-mode: 'public'
```

> The experimental `public` mode discovers new items from your public Workshop pages without a Steam key. You can also supply item IDs or use a Steam API key. [Compare modes and restrictions](docs/guide.md#steam-modes)

### 3. Preview and publish

Open **Actions → Daily profile cards → Run workflow** on the default branch. Leave **Publish** unchecked to review the counts in the run summary. Run again with **Publish** checked to enable daily updates.

The workflow runs daily at **00:17 UTC**. It stores the cards in your repository, updates the card section of `README.md` and saves daily totals in `profile/history.json`.

## Local preview

Run this command from the project directory and open `preview.html` in your browser. The demo uses built-in sample data and works offline.

```sh
python -m profile_cards --demo --preview-html preview.html
```

[All options](docs/guide.md#configuration) · [Troubleshooting](docs/guide.md#troubleshooting) · [Development](docs/development.md) · [Credits](THIRD_PARTY.md)
