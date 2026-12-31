"""Finds an Xbox game's page in Microsoft's store.

GOG Galaxy knows an Xbox game by its Xbox number, the Xbox app wants the store's number.
Microsoft's public store list translates: no account, and it's only asked when Install is pressed.
"""

from __future__ import annotations

import re

import requests

import names

LIST = "https://displaycatalog.mp.microsoft.com/v7.0/products/lookup"


class StoreError(Exception):
    """Said to the owner as it is, so in plain words."""


def _get(title_id: str) -> list[dict]:
    try:
        r = requests.get(LIST, timeout=12, params={"market": "US", "languages": "en-US", "alternateId": "XboxTitleId",
                                                   "value": title_id, "fieldsTemplate": "Details"})
        if r.status_code == 404:
            return []
        r.raise_for_status()
        found = r.json().get("Products")
    except (requests.RequestException, ValueError, AttributeError) as exc:
        raise StoreError(f"Couldn't reach Microsoft's store ({exc.__class__.__name__}). Is the internet working?") from None
    return [p for p in found or [] if isinstance(p, dict)]


def product(title_id: str, name: str) -> str:
    """The store's number for this game, such as 9N8CD0XZKLP4. "" when the store doesn't have it (any more)."""
    def title(p: dict) -> str:
        return str(((p.get("LocalizedProperties") or [{}])[0] or {}).get("ProductTitle") or "")

    found = [p for p in _get(title_id) if re.fullmatch(r"[0-9A-Z]{12}", str(p.get("ProductId") or "")) and p.get("ProductKind") == "Game"]
    # Often there's one for the console and one "(Win)" or "(PC)"
    found.sort(key=lambda p: (not re.search(r"\b(win|windows|pc)\b", title(p), re.I), names.norm(title(p)) != names.norm(name)))
    return found[0]["ProductId"] if found else ""
