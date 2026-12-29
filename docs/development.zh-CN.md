# 本地开发

[返回项目首页](../README.zh-CN.md) · [English](development.md) · [使用指南](guide.zh-CN.md)

## 本地预览与测试

使用 Python 3.11 或更高版本，在源码目录运行以下命令。第一条命令用虚构数据生成可以直接双击打开的 `preview.html`，全程离线。第二条把用户名和工坊链接换成自己的即可。

```sh
python -m profile_cards --demo --preview-html preview.html
python -m profile_cards --github-username YOUR_LOGIN --steam-account "https://steamcommunity.com/id/YOUR_CUSTOM_URL/" --preview-html preview.html
python -m profile_cards --demo --write --output-dir out
python -m unittest discover -s tests -v
python tools/bundle.py
```

命令行默认只打印统计。`--write` 只写入本地文件，不执行 Git 提交。要使用 GitHub 身份验证，可配置环境变量 `GH_TOKEN`。密钥不要写进命令或公开代码。

## 作为独立项目发布

把源码发布到独立仓库后，可用 `python tools/bundle.py --pin 仓库所有者/仓库名 完整提交SHA` 生成安装文件。提交 SHA 使用完整的 40 位值。

- `dist/profile-cards-starter.zip` 含可本地运行的 Action，使用者可以直接解压到个人主页仓库。
- `dist/profile-cards.yml` 引用已发布仓库的指定版本。使用者只需把这一个文件放到个人主页仓库的 `.github/workflows/`，再配置自己的账号。授予发布权限和密钥前，请检查引用版本。
