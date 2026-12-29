"""Build a single local HTML preview from the generated block only."""
from base64 import b64encode
import re

from .common import Problem


def save(path, body, assets, demo):
    if path.suffix.lower() != ".html" or path.is_symlink():
        raise Problem("Choose a regular .html file for the preview.")

    def inline(match):
        art = assets[match[1]].encode("utf-8")
        return 'src="data:image/svg+xml;base64,' + b64encode(art).decode("ascii") + '"'

    # The card markup is HTML already. Never pass through unrelated README content.
    html = re.sub(r'src="\./profile/cards/([\w-]+\.svg)"', inline, body)
    html = html.replace(' · <a href="./profile/history.json">History</a>', "")
    html = html.replace("<details>", "<details open>", 1)
    if demo:
        html = re.sub(r' href="[^"]+"', "", html)
        html = html.replace("<p><strong>Offline demo with fictional data</strong></p>", "")
    tag = "Fictional demo · links disabled" if demo else "Local preview"
    content = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'">
<title>Profile Cards</title>
<style>
*{box-sizing:border-box}body{color:#f0f6fc;background:#0d1117;margin:0;font:16px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Arial,sans-serif}
main{max-width:1090px;margin:auto;padding:21px 22px}
header{font-size:14px;border-bottom:1px solid #30363d;display:flex;justify-content:space-between;padding-bottom:14px;margin-bottom:18px}
small,sub{color:#9aa9be}summary{cursor:pointer}img{max-width:100%;height:auto}
@media(max-width:600px){main{padding:12px 9px}header{font-size:13px}}
</style></head><body><main>
"""
    content += f"<header><b>Profile Cards</b><small>{tag}</small></header>"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content + html + "</main></body></html>\n", encoding="utf-8")
