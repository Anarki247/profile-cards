"""Optional public Steam store images. Rendered cards do not load remote files."""
import json
import re
import time
from urllib.parse import urlencode
from urllib.request import Request, build_opener

from .common import AGENT, STEAM, NoRedirect, clean


def add_game_icons(items):
    """Fetch public Steam community icons once per game. No API key goes to a CDN."""
    from base64 import b64encode
    from http.client import HTTPException

    ids = sorted({row["game"] for row in items.values()})
    games = {}
    client = build_opener(NoRedirect)
    headers = {"User-Agent": AGENT}
    # Icon delivery is optional. Limit its total time even if a CDN is unreachable.
    stop_at = time.monotonic() + 40

    def public_read(url, limit):
        remaining = stop_at - time.monotonic()
        if remaining <= 0:
            raise TimeoutError
        with client.open(Request(url, headers=headers), timeout=min(6, remaining)) as result:
            payload = result.read(limit + 1)
            if len(payload) > limit:
                raise ValueError
            return payload

    for pos in range(0, len(ids), 30):
        group = ids[pos:pos + 30]
        request = {"ids": [{"appid": appid} for appid in group],
                   "context": {"country_code": "US", "language": "english"},
                   "data_request": {"include_assets": True}}
        url = STEAM + "/IStoreBrowseService/GetItems/v1/?" + urlencode(
            {"input_json": json.dumps(request, separators=(",", ":"))})
        try:
            results = json.loads(public_read(url, 1_500_000))["response"]["store_items"]
            if not isinstance(results, list):
                continue
        except (OSError, ValueError, KeyError, TypeError, HTTPException):
            continue
        for row in results:
            if not isinstance(row, dict):
                continue
            appid = row.get("appid")
            if type(appid) is not int or appid not in group or appid in games:
                continue
            extra = games[appid] = {}
            if isinstance(row.get("name"), str):
                extra["game_name"] = clean(row["name"])
            assets = row.get("assets")
            icon = assets.get("community_icon") if isinstance(assets, dict) else None
            if not isinstance(icon, str) or not re.fullmatch(r"[A-Fa-f0-9]{40}", icon):
                continue
            for prefix in ("https://shared.fastly.steamstatic.com/community_assets/images/apps/",
                           "https://cdn.cloudflare.steamstatic.com/steamcommunity/public/images/apps/"):
                try:
                    jpeg = public_read(f"{prefix}{appid}/{icon}.jpg", 32768)
                    if jpeg.startswith(b"\xff\xd8\xff") and jpeg.endswith(b"\xff\xd9"):
                        extra["game_jpg"] = b64encode(jpeg).decode("ascii")
                        break
                except (OSError, ValueError, HTTPException):
                    continue
    for row in items.values():
        row.update(games.get(row["game"], {}))
    return sum("game_jpg" in extra for extra in games.values())
