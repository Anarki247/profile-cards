"""Small HTTP helpers. Credentials stay on the API host for which they were issued."""
import json
import time
import unicodedata
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

AGENT = "Profile-Cards/0.1 (public profile statistics)"
STEAM = "https://api.steampowered.com"


class Problem(Exception):
    """Message suitable for a public Actions log. Never include a key, body or query."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class CommunityRedirect(HTTPRedirectHandler):
    max_redirections = 4

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl)[:2] != ("https", "steamcommunity.com"):
            raise Problem("Steam Community redirected to a different site.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _read(url, label, headers, *, data=None, community=False):
    host = urlsplit(url)[:2]
    allowed = ("steamcommunity.com",) if community else ("api.github.com", "api.steampowered.com")
    if host[0] != "https" or host[1] not in allowed:
        raise Problem("Unsupported API host.")
    for key in headers:
        if key.lower() == "authorization" and host[1] != "api.github.com":
            raise Problem("GitHub credentials cannot be sent to this endpoint.")
        if key.lower() == "x-webapi-key" and host[1] != "api.steampowered.com":
            raise Problem("Steam credentials cannot be sent to this endpoint.")
    req = Request(url, headers={"User-Agent": AGENT, **headers}, data=data)
    opener = build_opener(CommunityRedirect if community else NoRedirect)
    for attempt in range(3):
        try:
            with opener.open(req, timeout=20) as result:
                limit = 6_000_000 if community else 24_000_000
                payload = result.read(limit + 1)
                if len(payload) > limit:
                    raise Problem(f"{label} response too large.")
                return payload.decode("utf-8-sig")
        except HTTPError as exc:
            error = f"{label} HTTP {exc.code}"
            exc.close()
            if exc.code < 500 and exc.code != 408:
                break
        except (OSError, URLError, UnicodeError, ValueError, HTTPException):
            error = f"{label} unavailable or invalid response."
        if attempt < 2:
            time.sleep(2 ** attempt)
    raise Problem(error)


def public_page(url: str) -> str:
    return _read(url, "Steam Community", {"Accept-Language": "en-US,en;q=0.9"}, community=True)


def fetch(url, label, *, headers, data=None):
    try:
        return json.loads(_read(url, label, headers, data=data))
    except (UnicodeError, ValueError, RecursionError):
        raise Problem(f"{label} did not return valid JSON.") from None


def number(value):
    if type(value) is int and value >= 0:
        return value
    raise Problem("Expected a nonnegative integer in a statistics field.")


def clean(value):
    if not isinstance(value, str):
        raise Problem("Invalid text field in the public data.")
    return " ".join("".join(c if not unicodedata.category(c).startswith("C") else " "
                            for c in value).split())
