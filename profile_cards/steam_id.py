"""Resolve Steam Community profile identifiers without a Web API key."""

import re
from xml.etree import ElementTree

from .common import Problem, public_page


_ID = re.compile(r"[0-9]{17}")
_VANITY = re.compile(r"[a-zA-Z0-9_-]{1,64}")
_PROFILE = re.compile(
    r"(?i:https://steamcommunity\.com)/(profiles|id)/([a-zA-Z0-9_-]{1,64})"
    r"(?:/(?:myworkshopfiles|sharedfiles|workshop))?/?(?:[?#][^\s\\]*)?",
    re.ASCII,
)
_INVALID = (
    "Enter a 17-digit SteamID64, a custom Steam URL name, or an HTTPS "
    "steamcommunity.com profile or Workshop URL."
)
_UNRESOLVED = (
    "Steam did not return a matching profile. Check your custom URL name "
    "or use your 17-digit SteamID64."
)


def _lookup(vanity: str) -> str:
    # Always build a fresh URL. Neither the original URL nor its query is fetched.
    xml = public_page(f"https://steamcommunity.com/id/{vanity}/?xml=1")
    if "<!DOCTYPE" in xml:
        raise Problem(_UNRESOLVED)
    try:
        profile = ElementTree.fromstring(xml)
    except (ElementTree.ParseError, ValueError):
        raise Problem(_UNRESOLVED) from None

    ids = profile.findall("steamID64")
    if profile.tag != "profile" or len(ids) != 1:
        raise Problem(_UNRESOLVED)
    steam_id = (ids[0].text or "").strip()
    name = profile.findtext("customURL", "").strip()
    if not _ID.fullmatch(steam_id) or (name and name.lower() != vanity.lower()):
        raise Problem(_UNRESOLVED)
    return steam_id


def resolve(value: str) -> str:
    """Resolve a SteamID64, exact vanity slug, or profile/Workshop URL."""
    if not isinstance(value, str):
        raise Problem(_INVALID)
    value = value.strip()
    if _ID.fullmatch(value):
        return value
    if match := _PROFILE.fullmatch(value):
        kind, identifier = match.groups()
        if kind == "id":
            return _lookup(identifier)
        if _ID.fullmatch(identifier):
            return identifier
    elif _VANITY.fullmatch(value) and not value.isdigit():
        return _lookup(value)
    raise Problem(_INVALID)
