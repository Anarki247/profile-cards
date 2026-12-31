# Profile Cards 使用指南

[返回项目首页](../README.zh-CN.md) · [English](guide.md) · [工作流示例](../examples/daily.yml) · [Action 参数](../action.yml)

## 安装与更新

项目只用 Python 3.11 及以上版本的标准库。GitHub Actions 将 SVG 直接保存在个人主页仓库里，无需另外部署图片服务器。

1. 在源码目录运行 `python tools/bundle.py` 生成 `dist/profile-cards-starter.zip`。打开你的公开个人主页仓库 `用户名/用户名`。将 `profile-cards-starter.zip` 解压到仓库根目录，确保包含隐藏目录 `.github`。安装包不含 README、个人数据或密钥。如果有同名文件，先检查再合并。使用源码安装时，复制 `action.yml`、`profile_cards/` 和随附的[许可证](../LICENSE)、[来源说明](../THIRD_PARTY.md)，并将 [examples/daily.yml](../examples/daily.yml) 放到 `.github/workflows/profile-cards.yml`。
2. 打开 **Settings → Secrets and variables → Actions → Variables → New repository variable**。GitHub 用户名默认取仓库所有者。要显示第三张卡片，在了解下方 Steam 模式后，把自己的公开主页或创意工坊链接填入 `PROFILE_STEAM_ACCOUNT`。普通配置均放在 [Repository variables](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-variables)。
3. 把工作流提交到默认分支。在 **Actions → Daily profile cards → Run workflow** 中先保持 **Publish** 未勾选。查看运行摘要的各项统计，这次不会改动主页。
4. 确认数字后，在默认分支再次运行并勾选 **Publish**。首次发布成功后，工作流计划在每天北京时间 **08:17** 更新。GitHub 调度可能延迟。要暂停更新，在 Actions 中停用该工作流。

如果以前已经装过个人版，先停用旧工作流，避免两个任务交替更新同一块 README。新版沿用原来的更新标记和历史记录格式。旧版的 `STEAM_ID` 需要改填到 `PROFILE_STEAM_ACCOUNT`。已有的 `STEAM_API_KEY` 可以留在 Secrets 中，示例仅在变量 `PROFILE_STEAM_MODE` 为 `api` 时才会把它传给 Action。

## 账号配置

在个人主页仓库打开 **Settings → Secrets and variables → Actions → Variables → New repository variable**，按需添加下表中的变量。

| Repository variable | Action 参数 | 填写方法 |
| --- | --- | --- |
| `PROFILE_GITHUB_USER` | `github-username` | GitHub 登录用户名，省略时使用仓库所有者。卡片优先显示公开昵称。 |
| `PROFILE_STEAM_ACCOUNT` | `steam-account` | 17 位 SteamID64、自定义网址名称，或者完整的 Steam 社区主页、创意工坊链接。留空关闭工坊卡片。 |
| `PROFILE_STEAM_MODE` | `steam-mode` | `public`、`items` 或 `api`，默认 `public` |
| `PROFILE_STEAM_ITEMS` | `steam-items` | `items` 模式使用，多个物品 ID 用英文逗号隔开 |
| `PROFILE_GAME_ICONS` | `game-icons` | 默认 `true`。设为 `false` 可关闭商店图标请求，使用内置插画。 |

也可以直接编辑工作流 `with` 中的公开参数。数字 ID 记得加引号。

```yaml
github-username: 'octocat'
steam-account: 'https://steamcommunity.com/id/YOUR_CUSTOM_URL/'
steam-mode: 'public'
```

Steam 链接形如 `https://steamcommunity.com/id/alex-mods/` 时，可以只填 `alex-mods`。纯数字的自定义名称请用完整链接。`https://steamcommunity.com/profiles/你的17位ID/myworkshopfiles/` 也可以直接粘贴。链接里的筛选参数会被忽略。自定义名称依赖 Steam 旧版公开 XML 查询，遇到解析失败就改用 17 位 ID。**不要填写 Steam 私人登录名、密码或可能重名的显示昵称。**

## 三种工坊统计方式

| 模式 | Steam 密钥 | 作品来源 |
| --- | --- | --- |
| `public` | 不需要 | 实验性自动发现。逐页读取未登录访客能看到的工坊物品列表，核对数量，再按 ID 批量获取详情。新公开作品会在下次成功运行时出现。 |
| `items` | 不需要 | 填写例如 `123456789,987654321` 的物品 ID 列表。搭配 17 位 SteamID64 可以完全跳过社区网页，新增作品时更新列表。 |
| `api` | 需要 | 调用 `GetUserFiles` 自动枚举作品。将 `STEAM_API_KEY` 添加到 **Repository secrets**，并将 `PROFILE_STEAM_MODE` 设为 `api`。 |

**启用前请查看 [Steam 订户协议第 4.C 节](https://store.steampowered.com/agreement/?l=english#4)和 [Web API 使用条款](https://steamcommunity.com/dev/apiterms)。** Steam 对自动化交互有限制，公开网页也会改版。请仅在获准的情况下使用网页自动发现。希望免密钥且仅使用 API 时，选 `items` 并填 17 位 SteamID64。两种免密钥方式都用 [GetPublishedFileDetails](https://partner.steamgames.com/doc/webapi/ISteamRemoteStorage#GetPublishedFileDetails) 查询统计。

请只展示自己的公开作品。脚本按作者 ID、公开状态和封禁状态筛选。详情接口有时不提供作品类型，`items` 模式请填具体物品 ID，避免混入合集。订阅量按作品累加，一个人订阅两件会算两次。游戏图标获取失败会回退到插画。

## 统计和公开范围

- **GitHub** 统计 GitHub 搜索能查到的公开默认分支提交，以及自己拥有的公开非 Fork 仓库和它们获得的 Stars。贡献日历还包含其他活动，两者可能不同。
- **External PRs** 统计向其他账号或组织仓库发起的公开 PR。**Merged** 只统计 GitHub 标为已合并的 PR。对于已关闭且未合并的 PR，如果上游默认分支有一条署名给原作者的提交，且完整采用了补丁，卡片会单独标记为 **Adopted**。点击这一行左侧可查看原 PR，点击右侧 **Commit** 可核对上游提交。语言提示抽样最近 12 条 PR，每条最多 100 个变更文件。
- 脚本还会核对仓库贡献者名单的前 500 条记录。若名单更新有延迟，后续每日运行时会重新核对。
- 只检查目标为上游默认分支、改动少于 100 个文件的纯文本补丁。脚本在每个仓库的默认分支查找该作者最近 100 条署名提交，每条 PR 最多比对 5 个候选。优先检查和 PR 最后一次提交 SHA 相同的记录，其次按提交时间与 PR 关闭时间的距离从近到远检查。
- 文件名、变更状态、补丁原文、文件内容 SHA 和行数必须全部匹配。每个上游提交只能证明一条 PR 被采纳。本人重新提交后已合并的改动只计入合并。每次运行最多额外查询 24 次 GitHub API，证据不全或查询额度用尽时，未能确认的 PR 仍显示为 **Closed**。
- **Repo stars** 汇总至少有一条 PR 被合并或采纳的仓库当前获得的 Stars，每个仓库只计一次。每日历史中的 `closed` 包含 `adopted`，两项不能相加。`merged_projects` 和 `merged_project_stars` 保持只计直接合并的口径，`accepted_projects` 和 `accepted_project_stars` 则涵盖合并与采纳。
- **Steam Workshop** 展示当前订阅、历史订阅、收藏和浏览量。发布后，访问者能从 GitHub 主页进入 Steam 账号及作品页面。
- 首次生成会在 `README.md` 末尾追加卡片。已有 `profile:daily:start` 和 `profile:daily:end` 这对 HTML 注释时，只更新中间内容。SVG 位于 `profile/cards/`，`profile/history.json` 按北京时间每天保存一条汇总，同一天重复运行只更新当天。换号前可先归档历史，避免混在一起。
- 公开标题、链接、缩略图和统计会进入 Git 历史，关闭展示不会清除旧提交。生成文件不含密钥或原始接口响应。模板使用 GitHub 内置令牌，发布需要默认分支允许推送。

## 常见问题

- 列表私密、返回空数据、分页不完整或网页结构改变时，会中止本次发布，保留已有主页。可改用数字 ID、`items` 或 `api` 模式。最多检查 100 页和 3,000 件作品。
- 大型账号可能触发 GitHub 搜索限流。脚本按日期拆分超过 1,000 条的查询，核心统计残缺、翻页结果不一致或单日命中超过 1,000 条时会停止。
- 无法推送时检查默认分支保护和工作流写入权限。存在同名的无关 SVG 或 README 更新标记损坏时会停止，便于先排查冲突。
- [定时任务](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)从默认分支读取。如果手动预览成功但定时任务跳过，请先在默认分支勾选 **Publish** 成功运行一次。

[本地预览、测试与发布](development.zh-CN.md) · [MIT 许可证](../LICENSE) · [第三方素材与灵感来源](../THIRD_PARTY.md)
