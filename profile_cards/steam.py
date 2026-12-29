"""Get an author's public Workshop items. Public mode never uses Steam credentials."""
from html.parser import HTMLParser
import re
from urllib.parse import parse_qs, urlencode, urlsplit

from .common import Problem, STEAM, clean, fetch, number, public_page

WORKSHOP = "https://steamcommunity.com/profiles/{}/myworkshopfiles/"
ITEM = "https://steamcommunity.com/sharedfiles/filedetails/?id="
_BATCH = 30
_MAX_PAGES = 100
_ID = re.compile(r"[1-9][0-9]{0,19}")
_PAGING = re.compile(r"Showing\s+([\d,]+)\s*[-–]\s*([\d,]+)\s+of\s+([\d,]+)\s+entr(?:y|ies)", re.I)
_INCOMPLETE = "Incomplete Steam Workshop results. Retry later or use items / api mode."


def _check(condition):
    if not condition:
        raise Problem(_INCOMPLETE)


def _check_owner(sid):
    if not isinstance(sid, str) or not re.fullmatch(r"[0-9]{17}", sid):
        raise Problem("Expected a 17-digit SteamID64.")


def _item_link(href, fid):
    """Ignore unrelated links and reject conflicting IDs. Never follow the href."""
    try:
        link = urlsplit(href)
    except ValueError:
        return False
    if (link.scheme, link.netloc.lower()) not in {
        ("", ""), ("", "steamcommunity.com"), ("https", "steamcommunity.com")
    }:
        return False
    if link.path.removesuffix("/") not in {"/sharedfiles/filedetails", "/workshop/filedetails"}:
        return False
    _check(parse_qs(link.query, keep_blank_values=True).get("id") == [fid])
    return True


class Listing(HTMLParser):
    """Only accept the published item links, never IDs from comments or page scripts."""

    def __init__(self):
        super().__init__()
        self.item_ids = []
        self.paging = []
        self._label = None

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        classes = (attr.get("class") or "").split()
        if tag == "div" and "workshopBrowsePagingInfo" in classes:
            self._label = []
        if tag == "a" and "ugc" in classes and "data-publishedfileid" in attr:
            fid = attr.get("data-publishedfileid") or ""
            if "href" in attr and not _item_link(attr["href"] or "", fid):
                return
            _check(_ID.fullmatch(fid))
            self.item_ids.append(fid)

    def handle_data(self, data):
        if self._label is not None:
            self._label.append(data)

    def handle_endtag(self, tag):
        if tag == "div" and self._label is not None:
            label = " ".join(self._label)
            self._label = None
            match = _PAGING.search(label)
            if match:
                self.paging.append(tuple(int(n.replace(",", "")) for n in match.groups()))


def discover(sid: str) -> list[str]:
    """Read only logged-out, English 'Items' pages on the specified profile."""
    _check_owner(sid)
    found = {}
    total = None
    for page in range(1, _MAX_PAGES + 1):
        query = urlencode(dict(l="english", browsefilter="myfiles", p=page, numperpage=_BATCH))
        listing = Listing()
        listing.feed(public_page(WORKSHOP.format(sid) + "?" + query))
        listing.close()
        if not listing.paging and not found:
            raise Problem("Cannot read a public Workshop listing. Check visibility, or set "
                          "steam-mode to items / api. No previous statistics were replaced.")
        _check(len(set(listing.paging)) == 1)
        first, last, count = listing.paging[0]
        if total is None:
            total = count
        _check(total == count and 0 < count <= _MAX_PAGES * _BATCH)
        _check(first == len(found) + 1 and first <= last <= total)
        _check(len(listing.item_ids) == last - first + 1)
        for fid in listing.item_ids:
            _check(fid not in found)
            found[fid] = None
        if len(found) == total:
            return list(found)
    raise Problem(_INCOMPLETE)


def _item_ids(text):
    ids = re.split(r"[\s,]+", text.strip()) if isinstance(text, str) else []
    if not ids or len(ids) > _MAX_PAGES * _BATCH or not all(_ID.fullmatch(x) for x in ids):
        raise Problem("items mode requires a comma-separated list of numeric Workshop item IDs.")
    return list(dict.fromkeys(ids))


def _details(ids):
    for start in range(0, len(ids), _BATCH):
        batch = ids[start:start + _BATCH]
        body = {"itemcount": str(len(batch))}
        body.update({f"publishedfileids[{i}]": fid for i, fid in enumerate(batch)})
        result = fetch(STEAM + "/ISteamRemoteStorage/GetPublishedFileDetails/v1/",
                       "Steam GetPublishedFileDetails",
                       data=urlencode(body).encode("ascii"),
                       headers={"Content-Type": "application/x-www-form-urlencoded"})["response"]
        rows = result["publishedfiledetails"]
        _check(result.get("result", 1) == 1 and isinstance(rows, list))
        _check(len(rows) == len(batch) and {str(r["publishedfileid"]) for r in rows} == set(batch))
        yield from rows


def _authorized(sid, key):
    if not isinstance(key, str) or not key.strip():
        raise Problem("api mode requires a private STEAM_API_KEY secret.")
    total = None
    seen = set()
    for page in range(1, _MAX_PAGES + 1):
        query = urlencode(dict(steamid=sid, appid=0, type="myfiles", filetype=0,
                               page=page, numperpage=_BATCH, return_vote_data="false"))
        result = fetch(STEAM + "/IPublishedFileService/GetUserFiles/v1/?" + query,
                       "Steam GetUserFiles", headers={"x-webapi-key": key})["response"]
        if total is None:
            total = number(result["total"])
        rows = result.get("publishedfiledetails")
        _check(rows and result["total"] == total and result["startindex"] == len(seen) + 1)
        for row in rows:
            fid = str(row["publishedfileid"])
            _check(fid not in seen and _ID.fullmatch(fid))
            seen.add(fid)
            yield row
        if len(seen) == total:
            return
        _check(len(seen) < total)
    raise Problem(_INCOMPLETE)


def collect(sid, mode="public", *, key="", item_ids=""):
    """Return only public items by this creator. Do not persist raw responses."""
    _check_owner(sid)
    if mode not in ("public", "items", "api"):
        raise Problem("steam-mode must be public, items or api.")
    try:
        if mode == "api":
            result = _authorized(sid, key)
        else:
            ids = discover(sid) if mode == "public" else _item_ids(item_ids)
            result = _details(ids)
        items = {}
        for row in result:
            _check(row["result"] == 1)
            fid = str(row["publishedfileid"])
            _check(fid not in items and _ID.fullmatch(fid))
            if (number(row["visibility"]) != 0 or row["banned"] not in (0, False)
                    or str(row["creator"]) != sid):
                continue
            # The Workshop Items page excludes collections. The older details
            # endpoint does not expose file_type. Explicit lists must contain items.
            if mode == "api" and number(row["file_type"]) != 0:
                continue
            if mode != "api" and row.get("file_type", 0) != 0:
                continue
            items[fid] = dict(
                title=clean(row["title"]), game=number(row["consumer_appid" if mode == "api" else "consumer_app_id"]),
                active=number(row["subscriptions"]), lifetime=number(row["lifetime_subscriptions"]),
                favorites=number(row["favorited"]), views=number(row["views"]),
            )
        if not items:
            raise Problem("No verified public Workshop items for this owner. Check the Steam account and item IDs.")
        stats = {field: sum(item[field] for item in items.values())
                 for field in ("active", "lifetime", "favorites", "views")}
        stats.update(items=len(items), games=len({item["game"] for item in items.values()}))
        return stats, items
    except (KeyError, AttributeError, TypeError, ValueError) as exc:
        raise Problem(_INCOMPLETE) from exc
