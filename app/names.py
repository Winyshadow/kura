"""Game names: tidy them up, and tell when two stores mean the same game."""

from __future__ import annotations

import re
from functools import lru_cache

# Only the words for "the same game with extras". Remastered, Definitive, Enhanced and Special
# are left alone: those are often a different game (Skyrim and Skyrim Special Edition).
_EDITION = re.compile(
    r"(?:\s|[:\-–—])+(?:(?:digital )?deluxe|standard|gold|premium|ultimate|complete|"
    r"game of the year|goty)(?: edition)?\s*$", re.I)
# What the Xbox app adds to the names of PC games: "SUPERHOT - Windows 10", "RAGE 2 (PC)"
_FOR_PC = re.compile(r"[\s:\-–—]+(?:for )?\(?(?:pc|win(?:dows)?(?: ?1[01])?|game preview)\)?\s*$", re.I)


def clean(name: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[™®©]", "", str(name or ""))).strip()


@lru_cache(maxsize=30000)
def norm(name: str) -> str:
    """For comparing: lower case, no punctuation. "Baldur's Gate 3" and "Baldurs Gate 3" match."""
    text = re.sub(r"['’`]", "", clean(name).lower()).replace("&", " and ").replace("_", " ")
    return " ".join(re.sub(r"[^\w]+", " ", text).split())


def on_pc(name: str) -> str:
    """norm(), without the "(PC)" that one list adds and the installed game itself doesn't have."""
    return norm(_FOR_PC.sub("", clean(name))) or norm(name)


def without_edition(name: str) -> str:
    name = clean(name)
    while True:
        shorter = _FOR_PC.sub("", _EDITION.sub("", name)).rstrip(" :-–—")
        if shorter == name or not shorter:
            return name
        name = shorter


@lru_cache(maxsize=30000)
def key(name: str) -> str:
    """norm(), without edition words at the end."""
    return norm(without_edition(name))


# Makers' names that one store puts in front of the title and another leaves out. Only these: any
# other front part can be another game ("Bridge Constructor: The Walking Dead").
_MAKERS = ("tom clancys", "sid meiers", "marvels", "american mcgees", "clive barkers")


def without_maker(k: str) -> str:
    """"tom clancys rainbow six siege" -> "rainbow six siege", else ""."""
    return next((k[len(m) + 1:] for m in _MAKERS if k.startswith(m + " ")), "")
