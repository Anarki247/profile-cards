# Profile Cards guide

[Back to README](../README.md) · [简体中文](guide.zh-CN.md) · [Workflow](../examples/daily.yml) · [Action inputs](../action.yml)

## Install and update

The generator uses Python 3.11+ and the standard library. GitHub Actions stores the SVGs in your public profile repository. You do not need a separate image server.

1. Run `python tools/bundle.py` in the source directory to build `dist/profile-cards-starter.zip`. In your public `USERNAME/USERNAME` profile repository, install the contents of `profile-cards-starter.zip`, including the hidden `.github` folder. To install from source, copy `action.yml` and `profile_cards/` to the repository root and [examples/daily.yml](../examples/daily.yml) to `.github/workflows/profile-cards.yml`. Keep the [license](../LICENSE) and [credits](../THIRD_PARTY.md) with the copied code. Check for existing files with the same names before copying.
2. Open **Settings → Secrets and variables → Actions → Variables**. Set `PROFILE_STEAM_ACCOUNT` to your public Steam profile or Workshop URL if you want the third card. GitHub defaults to the repository owner. To override this, set `PROFILE_GITHUB_USER` to a login such as `octocat`. See the [Steam modes](#steam-modes) before enabling Steam.
3. Commit the workflow to the default branch. Under **Actions → Daily profile cards → Run workflow**, leave **Publish** unchecked for the first run. The run summary shows the counts without changing your README.
4. Run again on the default branch with **Publish** checked to write the cards and enable daily updates. The example requests a run at **00:17 UTC** each day. Dispatch can be delayed. Disable the workflow in Actions to pause updates.

Already have a statistics workflow? Disable the old job before switching. Only one job should manage this README block. The starter ships without a README or history file.

## Configuration

Add [repository variables](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-variables) under **Settings → Secrets and variables → Actions → Variables → New repository variable**. You can also replace the corresponding expressions under `with` in the workflow. Quote numeric IDs in YAML.

| Repository variable | Action input | Value |
| --- | --- | --- |
| `PROFILE_GITHUB_USER` | `github-username` | GitHub login, defaults to the repository owner. The card shows the public name when available. |
| `PROFILE_STEAM_ACCOUNT` | `steam-account` | Empty disables Steam. Accepts a 17-digit SteamID64, a Steam Community URL or its custom `/id/` name. |
| `PROFILE_STEAM_MODE` | `steam-mode` | `public` by default, `items` or `api` |
| `PROFILE_STEAM_ITEMS` | `steam-items` | Comma-separated item IDs for `items` mode |
| `PROFILE_GAME_ICONS` | `game-icons` | `true` by default. Use `false` for built-in artwork and no Steam Store lookups. |

For example, the following values can replace the first three inputs in the sample workflow.

```yaml
github-username: 'octocat'
steam-account: 'https://steamcommunity.com/id/YOUR_CUSTOM_URL/'
steam-mode: 'public'
```

Steam accepts the custom part of `https://steamcommunity.com/id/name/`, or the entire link including `/myworkshopfiles/`. Use the full URL for numeric custom names. Avoid private login names, passwords and non-unique display nicknames. Custom names use Steam's legacy public profile XML. A numeric SteamID64 skips this lookup. URL filters are ignored.

## Steam modes

| Mode | Steam key | How items are selected |
| --- | --- | --- |
| `public` | None | Experimental. Reads the logged-out Workshop Items pages, checks pagination and requests details for all discovered IDs. New public items appear on the next successful run. |
| `items` | None | Queries a list such as `123456789,987654321`. Pair it with a numeric SteamID64 to avoid Steam Community pages entirely. Keep this list up to date yourself. |
| `api` | Required | Uses `GetUserFiles`. Add `STEAM_API_KEY` as an **Actions repository secret**. The example passes it only when `PROFILE_STEAM_MODE` is `api`. |

**Before using automatic discovery**, review the [Steam Subscriber Agreement, section 4.C](https://store.steampowered.com/agreement/?l=english#4) and [Web API terms](https://steamcommunity.com/dev/apiterms). Steam restricts automated interactions. Public HTML discovery depends on the current page markup and has no guarantee of support or permission. Use it only where permitted. For a keyless API-only setup, choose `items` and a numeric SteamID64. Both keyless modes use [GetPublishedFileDetails](https://partner.steamgames.com/doc/webapi/ISteamRemoteStorage#GetPublishedFileDetails).

Use your own public contributions. Only public, unbanned items attributed to the configured creator are counted. Supply individual items in `items` mode since the details endpoint can omit the file type. Subscriptions are summed per item. A subscriber to two works contributes two subscriptions. Optional game thumbnails are embedded in SVG files with a fallback if the store is unavailable.

## What gets published

- **GitHub** shows indexed public default-branch commits, public non-fork repositories owned by the account and stars on those repositories. This differs from the contributions calendar.
- **External PRs** covers public PRs outside the account's own repositories. **Merged** counts PRs merged on GitHub. **Adopted** marks a closed, unmerged PR when a single commit on the upstream default branch credits the author and matches the entire patch. Select the row to open the original PR or **Commit** to inspect the upstream change. Language hints sample up to 100 filenames in each of the 12 most recent PRs.
- GitHub must also list the author among the first 500 contributors to the repository. This list can lag behind a merge. A later run can pick up the contribution once the list refreshes.
- Adoption checks cover PRs targeting the upstream default branch with text patches affecting fewer than 100 files. For each repository, the workflow looks at the author's 100 most recent commits on that branch. It checks up to five candidates per PR, prioritizing the original head SHA and then the commits closest to the closing time.
- File names, statuses, patch text, file content SHAs and line counts must match. Each commit can count toward only one adoption. A resubmission merged under the same account counts only as a merge. Checks share a budget of 24 additional GitHub API lookups per run. A PR stays **Closed** if the evidence is incomplete or the budget runs out before verification.
- **Repo stars** counts the current stars of each repository with a merged or adopted PR once. In daily history, `adopted` is a subset of `closed`. The `merged_projects` and `merged_project_stars` fields still cover merges only. The `accepted_projects` and `accepted_project_stars` fields cover both outcomes.
- **Steam** shows current and lifetime subscriptions, favorites and views. A public card connects your GitHub identity with your Steam profile and items.
- The Action appends a section to `README.md` or replaces the section between the `profile:daily:start` and `profile:daily:end` HTML comments. It saves linked SVGs in `profile/cards/` and daily aggregate counts in `profile/history.json`. Repeated runs on the same UTC+8 date update one entry. Clear or archive the history before switching users if you want separate timelines.
- Activity names, links and statistics become public in Git history. Prior commits remain accessible after you disable the workflow or change an item's visibility. Neither secrets nor raw API payloads are written to the generated files. The example uses the built-in GitHub token and requires write access to the default branch to publish.

## Troubleshooting

- If Steam changes the page format, hides the listing, or returns an empty or incomplete response, the run stops before publishing. Try a numeric ID, `items` or `api`. Discovery is limited to 100 pages and at most 3,000 items.
- GitHub search can be incomplete or rate-limited for large accounts. Date splitting handles the 1,000-result search window. Runs stop on incomplete core statistics, inconsistent pages or more than 1,000 matches in one day.
- If publishing fails, check workflow permissions and branch protection. Only a default-branch run can push. If an existing SVG is unrelated or the marker pair is damaged, the generator stops so you can inspect it.
- [Scheduled workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) run on the default branch. If the first manual preview works but daily updates are skipped, run with **Publish** checked once.

[Local preview, tests and distribution](development.md) · [MIT license](../LICENSE) · [Credits](../THIRD_PARTY.md)
