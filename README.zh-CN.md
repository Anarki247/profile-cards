<div align="center">
  <h1>Profile Cards</h1>
  <p><a href="README.md">English</a> | <strong>简体中文</strong></p>
  <p>用可展开的卡片展示你的 GitHub 贡献和 Steam 创意工坊作品，每天自动更新。</p>
  <p>
    <a href="examples/daily.yml"><img src="docs/badges/actions.svg" alt="GitHub Actions 每日更新"></a>
    <a href="docs/development.zh-CN.md"><img src="docs/badges/python.svg" alt="Python 3.11 及以上版本"></a>
    <a href="LICENSE"><img src="docs/badges/license.svg" alt="MIT 许可证"></a>
  </p>
  <p><a href="#快速安装"><strong>添加到我的主页</strong></a> · <a href="#本地预览">本地预览</a> · <a href="docs/guide.zh-CN.md">使用指南</a></p>
  <details>
    <summary><a id="demo"><img src="examples/overview.svg" width="93%" align="middle" alt="点击展开 GitHub、外部 PR 和 Steam 创意工坊示例卡片"></a></summary>
    <div>&emsp;<img src="examples/details.svg" width="93%" alt="按仓库统计的提交、PR 明细和订阅量前五名的工坊作品"></div>
  </details>
  <sub>点击卡片展开示例数据</sub>
</div>

## 卡片一览

| 卡片 | 总览 | 展开后 |
| --- | --- | --- |
| **GitHub** | 公开提交、仓库数、个人 Stars | 各仓库的提交分布、个人项目和外部 Issue |
| **External PRs** | 已合并、已采纳和开放的 PR 数量，项目 Stars | 原 PR 和采纳补丁的上游提交链接 |
| **Steam Workshop** | 当前及历史订阅、收藏、浏览量 | 订阅量前五名及所属游戏，可继续展开全部作品 |

**Adopted** 表示原 PR 已关闭，但上游完整采纳了补丁，并保留你的作者署名。项目 Stars 汇总合并过你的 PR 或采纳过你补丁的外部仓库，每个仓库只算一次。个人 Stars 来自自己的非 Fork 仓库。[统计说明](docs/guide.zh-CN.md#统计和公开范围)

## 快速安装

### 1. 添加 GitHub Actions 工作流

下载项目源码，用 Python 3.11 或更高版本在源码目录运行以下命令。

```sh
python tools/bundle.py
```

将 `dist/profile-cards-starter.zip` 解压到公开的个人主页仓库 `用户名/用户名` 根目录，连同 `.github` 文件夹一起提交到默认分支。[也可以手动复制文件](docs/guide.zh-CN.md#安装与更新)。

### 2. 选择要展示的账号

前两张卡片默认使用仓库所有者的 GitHub 账号。只展示 GitHub 数据时，直接跳到第 3 步即可。

要添加 Steam 卡片，打开 **Settings → Secrets and variables → Actions → Variables**，新建 `PROFILE_STEAM_ACCOUNT`，填入公开工坊链接或 17 位 SteamID64。

也可以直接编辑[工作流](examples/daily.yml)。将最后一步 `with` 中的前三项替换为自己的信息，保留其余设置。

```yaml
github-username: 'YOUR_GITHUB_LOGIN'
steam-account: 'https://steamcommunity.com/id/YOUR_CUSTOM_URL/'
steam-mode: 'public'
```

> 实验性的 `public` 模式会自动查找你公开发布的作品，无需 Steam 密钥。[查看三种工坊模式与使用限制](docs/guide.zh-CN.md#三种工坊统计方式)

### 3. 预览并发布

在默认分支打开 **Actions → Daily profile cards → Run workflow**。首次运行保持 **Publish** 未勾选，在运行摘要中核对数字。确认后勾选 **Publish** 再运行一次。

发布后，GitHub Actions 每天北京时间 **08:17** 更新 `README.md` 中的卡片，并将当天的汇总写入 `profile/history.json`。

## 本地预览

在源码目录运行以下命令，再用浏览器打开 `preview.html`，即可离线体验示例卡片。

```sh
python -m profile_cards --demo --preview-html preview.html
```

[全部配置](docs/guide.zh-CN.md#账号配置) · [常见问题](docs/guide.zh-CN.md#常见问题) · [开发与发布](docs/development.zh-CN.md) · [素材与致谢](THIRD_PARTY.md)
