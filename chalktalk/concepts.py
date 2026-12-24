"""
chalktalk.concepts — what a pass concept attacks.

Every pass concept is built to put a defender, or one part of a coverage, in
conflict, and most are built against a particular coverage. This table says so
for the concepts the catalog carries, in the terms coaches use:

    stretch    horizontal  defenders spread side to side: spacing, four verticals
               vertical    a high-low on one defender: smash on the corner
               triangle    a high-low and a horizontal at once: stick, snag
               man         traffic and leverage that beat man: mesh, fades, rubs
    depth      quick (three steps or the gun equivalent), intermediate, deep
    conflict   the defender it is built to put in conflict
    beats      the coverages it is built to beat, in the catalog's own tags

Each concept is the answer most coaching references give first, not every
coverage it can work against: smash beats Cover 2, and is not listed against
Cover 3 because it can find a hole there.

A play is matched by its tags, so a coach's copy of Smash is still Smash after
a rename, and only a pass is matched: RPO Stick is a run with a throw, and the
self-scout counts it as a run. What a concept beats is added to the play's own
beater tags, so the Game panel's coverage picker lifts Mesh against Cover 1,
and the plan check asks the book for an answer to each coverage.

    from chalktalk.concepts import concept_of
    concept_of(book.get("Smash")).stretch      # "vertical"
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel

from .models.play import Play, PlayType

Stretch = Literal["horizontal", "vertical", "triangle", "man"]
Depth = Literal["quick", "intermediate", "deep"]


#: What each beater tag is built against, in the words a play sheet uses.
BEATS_WORDS = {"cover-3-beater": "Cover 3", "man-beater": "man", "cover-2-beater": "Cover 2",
               "cover-4-beater": "Cover 4", "two-high-beater": "two-high shells"}


def or_list(names: list[str]) -> str:
    """"Cover 1", "Cover 1 or Cover 4", "Cover 1, Cover 3 or Cover 4"."""
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " or " + names[-1]


class Concept(BaseModel):
    name: str
    stretch: Stretch
    depth: Depth
    conflict: str                   # "the corner"
    beats: list[str] = []           # beater tags: "cover-2-beater", "man-beater", ...

    def parts(self) -> list[str]:
        """The concept as a play sheet says it, a part at a time:
        ["Smash", "vertical stretch on the corner", "intermediate", "built for Cover 2"]."""
        looks = [BEATS_WORDS[t] for t in self.beats if t in BEATS_WORDS]
        return [self.name,
                "man beater" if self.stretch == "man" else f"{self.stretch} stretch on {self.conflict}",
                self.depth] + ([f"built for {or_list(looks)}"] if looks else [])


def _c(name, stretch, depth, conflict, *beats) -> Concept:
    return Concept(name=name, stretch=stretch, depth=depth, conflict=conflict, beats=list(beats))


_FLOOD = _c("Flood", "vertical", "intermediate", "the flat defender", "cover-3-beater")
_BOOT = _c("Boot", "vertical", "intermediate", "the flat defender, off run flow", "cover-3-beater")
_VERTS = _c("Four Verticals", "horizontal", "deep", "the deep thirds", "cover-3-beater")
_FADE = _c("Fade", "man", "quick", "the corner in man", "man-beater")

# Keyed by the tag that names the concept; a play takes the first of its tags
# that is a key. Aliases share one entry.
CONCEPTS: dict[str, Concept] = {
    # quick game
    "stick":        _c("Stick", "triangle", "quick", "the flat and hook defenders", "cover-3-beater"),
    "snag":         _c("Snag", "triangle", "quick", "the flat and curl defenders",
                       "cover-3-beater", "cover-2-beater"),
    "spacing":      _c("Spacing", "horizontal", "quick", "the underneath zones", "cover-3-beater"),
    "slant":        _c("Double Slant", "man", "quick", "inside leverage", "man-beater", "two-high-beater"),
    "seam-flat":    _c("Seam / Flat", "vertical", "quick", "the flat defender", "cover-3-beater"),
    "hitch-seam":   _c("Hitch / Seam", "vertical", "quick", "the two safeties", "cover-2-beater"),
    "fade":         _FADE,
    "back-shoulder": _c("Back Shoulder", "man", "quick", "the corner in man", "man-beater"),
    "rub":          _c("Rubs", "man", "quick", "defenders in man", "man-beater"),
    # intermediate
    "smash":        _c("Smash", "vertical", "intermediate", "the corner", "cover-2-beater"),
    "china":        _c("China", "vertical", "intermediate", "the corner", "cover-2-beater"),
    "curl-flat":    _c("Curl / Flat", "vertical", "intermediate", "the flat defender", "cover-3-beater"),
    "hank":         _c("Hank", "horizontal", "intermediate", "the underneath zones", "cover-3-beater"),
    "levels":       _c("Levels", "vertical", "intermediate", "the hook defender", "cover-3-beater"),
    "drive":        _c("Drive", "vertical", "intermediate", "the hook defender",
                       "cover-4-beater", "man-beater"),
    "shallow":      _c("Shallow Cross", "man", "intermediate", "defenders in man", "man-beater"),
    "mesh":         _c("Mesh", "man", "intermediate", "defenders in man", "man-beater"),
    "flood":        _FLOOD,
    "sail":         _FLOOD,
    "y-cross":      _c("Y-Cross", "vertical", "intermediate", "the flat and the deep third",
                       "cover-3-beater"),
    "cross":        _c("Y-Cross", "vertical", "intermediate", "the flat and the deep third",
                       "cover-3-beater"),
    "corner":       _c("Corner", "vertical", "intermediate", "the corner", "cover-2-beater"),
    "leak":         _c("Leak", "man", "intermediate", "defenders in man, off run flow", "man-beater"),
    "boot":         _BOOT,
    "naked":        _BOOT,
    "waggle":       _BOOT,
    "keeper":       _BOOT,
    # deep
    "verts":        _VERTS,
    "four-verticals": _VERTS,
    "dagger":       _c("Dagger", "vertical", "deep", "the hook defender and the safety",
                       "two-high-beater", "cover-3-beater"),
    "mills":        _c("Mills", "vertical", "deep", "the safety", "cover-4-beater"),
    "post-dig":     _c("Mills", "vertical", "deep", "the safety", "cover-4-beater"),
    "double-post":  _c("Double Post", "vertical", "deep", "the middle safety", "cover-3-beater"),
    "post-wheel":   _c("Post Wheel", "vertical", "deep", "the safety and the corner",
                       "cover-3-beater", "man-beater"),
    "scissors":     _c("Scissors", "vertical", "deep", "the safety and the corner", "cover-4-beater"),
    "deep-cross":   _c("Deep Cross", "man", "deep", "defenders in man", "man-beater", "cover-3-beater"),
    "shot":         _c("Play-action Shot", "vertical", "deep", "the safety, off the run fake",
                       "cover-3-beater"),
}

# The coverages the plan check asks the book to answer, most common first at
# the lower levels, with the beater tags that answer each (planner.BEATER_TAGS).
ANSWER_LOOKS: list[tuple[str, str]] = [("Cover 3", "cover 3"), ("Cover 1", "cover 1"),
                                       ("Cover 2", "cover 2"), ("Cover 4", "cover 4")]


def concept_of(p: Play) -> Optional[Concept]:
    """The pass concept a play is, from its tags; None for anything but a pass."""
    if p.play_type is not PlayType.PASS:
        return None
    return next((CONCEPTS[t] for t in p.tags if t in CONCEPTS), None)


def beater_tags(p: Play) -> list[str]:
    """The play's own beater tags and its concept's, each once."""
    c = concept_of(p)
    return list(dict.fromkeys(list(p.tags) + (c.beats if c else [])))


__all__ = ["Concept", "CONCEPTS", "ANSWER_LOOKS", "BEATS_WORDS", "concept_of", "beater_tags",
           "or_list"]
