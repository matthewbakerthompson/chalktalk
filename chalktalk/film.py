"""
chalktalk.film — what the other defense does, counted from a charted game.

Staffs chart an opponent's defense a row per snap: the down, the distance, the
front, the coverage, who came. This reads that chart and says what they do in
each part of the call sheet:

    from chalktalk import film

    got = film.load("central-week2.csv")       # or .xlsx
    print(got.text())                          # 58 snaps read, 6 rows left out ...
    book, _ = film.add(book, got)              # kept in the book's game plan
    for note in film.report(book).notes:
        print(note)                            # On 3rd & 7+ they have played Cover 1 on 8 of 10.

Columns are matched by what teams call them (DN, Down; COV, Coverage; Blitz,
Pressure), so a Hudl export or a staff's own spreadsheet both read. What was
used, what was ignored and any coverage it doesn't know are all in the result.

The planner reads the film back when no coverage is set for the snap: plays
built to beat what they usually play here come up, and so does quick game
where they bring pressure. A coverage the staff can see outranks it.
"""
from __future__ import annotations

import csv
import io
import math
import os
import re
import zipfile
import zlib
from collections import Counter
from typing import Optional
from xml.etree import ElementTree

from pydantic import BaseModel

from .concepts import or_list
from .models.gameplan import DEFAULT_SECTIONS, DriveState, FilmSnap, GamePlan, PlanSection
from .models.play import Playbook
from .models.situation import Hash
from .pressure import LOOKS, _and

#: How many charted snaps before a share is worth saying.
MIN_SNAPS = 4
#: The share that makes a coverage their call in a situation, and the share
#: that makes a second one worth a play.
MOSTLY, OFTEN = 0.5, 0.3
#: Pressure this often is something to plan for.
PRESSURE = 0.4
#: A situation stands out when it is this much over the whole chart, and by at
#: least this many snaps more than their usual rate would give.
STANDS_OUT, EXTRA = 0.2, 2

KNOWN = ("Cover 0", "Cover 1", "Cover 2", "Cover 2 Man", "Cover 3", "Cover 4", "Cover 6",
         "Tampa 2", "3 Under 3 Deep")


# ── reading a chart ──────────────────────────────────────────────────────────

_COLUMNS = {
    "odk": "odk",
    "dd": "d&d dd dndist dn&dist dn&distance downdist down&dist downdistance down&distance downanddistance",
    "down": "dn down downs",
    "distance": "dist distance togo ydstogo yardstogo ytg",      # not "yds": that is what the play gained
    "hash": "hash hashmark hashes",
    "yard_line": "yardln yardline ydline ydln yl ydl los ballon fieldposition fieldpos spot",
    "formation": "offform offformation formation form",
    "personnel": "personnel offpers offpersonnel pers opers",
    "front": "deffront front defensivefront dfront defform defformation defensiveformation",
    "coverage": "coverage coverages cov cvg cover defcoverage defcov passcoverage coveragename",
    "blitz": "blitz blitzes pressure pressures blitzname pressurename defblitz blitztype dog",
    "rushers": "rushers #rush rush# #rushers numrush numrushers numberofrushers #ofrushers rushcount",
}
_BY_NAME = {name: field for field, names in _COLUMNS.items() for name in names.split()}
_BLANK = {"", "-", "--", "n/a", "na", "none", "null", "?", "."}
_NO = {"n", "false", "base"}                            # and anything that starts with "no"
_YES = {"yes", "y", "x", "true", "blitz"}
_RUSHING = {"man", "men", "rush", "rusher", "rushers", "base", "bring", "send"}


def column(header: str) -> Optional[str]:
    """Which field a column heading means, or None for one this doesn't use. A
    remark in brackets, as in "Blitz (Y/N)", is not part of the name."""
    low = str(header).lower()
    for text in (low, re.sub(r"\(.*?\)", "", low)):
        field = _BY_NAME.get(re.sub(r"[^a-z0-9#&]", "", text))
        if field is not None:
            return field
    return None


_NAMED = {
    "zero": "Cover 0", "man free": "Cover 1", "mf": "Cover 1", "man-free": "Cover 1",
    "quarters": "Cover 4", "qtrs": "Cover 4", "quarter": "Cover 4",
    "2 man": "Cover 2 Man", "2-man": "Cover 2 Man", "2man": "Cover 2 Man", "man under": "Cover 2 Man",
    "two man": "Cover 2 Man", "tampa": "Tampa 2", "tampa 2": "Tampa 2",
    "qqh": "Cover 6", "quarter quarter half": "Cover 6",
    "fire zone": "3 Under 3 Deep", "firezone": "3 Under 3 Deep", "fz": "3 Under 3 Deep",
    "3 under 3 deep": "3 Under 3 Deep", "3 deep 3 under": "3 Under 3 Deep",
}


def coverage_name(text: str, words: Optional[dict[str, str]] = None) -> Optional[str]:
    """
    A coverage as this package names it: "C3", "3 Sky" and "Cov. 3" are Cover
    3, and so is "4 under 3 deep". A name it doesn't know is kept as it was
    written, and so is a shell ("1 High"), which could be more than one
    coverage. `words` maps a staff's own names ({"Bronco": "Cover 4"}).
    """
    raw = " ".join(str(text).split())
    low = raw.lower()
    if low in _BLANK:
        return None
    for mine, means in (words or {}).items():
        if mine.strip().lower() == low:
            return means
    bare = re.sub(r"^(?:coverage|cover|cov|c)\b\.?\s*|^c(?=\d)", "", low).strip()
    if bare in _NAMED or low in _NAMED:
        return _NAMED.get(bare) or _NAMED[low]
    said = " ".join(re.sub(r"[-,/]", " ", bare).split())
    if re.search(r"\b(?:fire ?zone|fz)\b", said):
        return "3 Under 3 Deep"
    deep, under = re.search(r"\b([1-4]) deep\b", said), re.search(r"\b(\d) under\b", said)
    m = deep or re.fullmatch(r"([012346])(?:\.0)?(?:\s+[a-z].*)?", said)
    if m and not re.search(r"\b(?:high|shell)\b", said) and (deep or not under):
        n = m.group(1)
        if deep and under and n == under.group(1) == "3":
            return "3 Under 3 Deep"
        return "Cover 2 Man" if n == "2" and re.search(r"\bman\b", said) else f"Cover {n}"
    return raw[0].upper() + raw[1:]


def _meanings(words: Optional[dict[str, str]]) -> dict[str, str]:
    """A staff's words, and the coverage each means: "cover 4" and "C4" are Cover 4."""
    out = {}
    for mine, typed in (words or {}).items():
        means = coverage_name(typed)
        if means not in KNOWN:
            raise ValueError(f"No coverage called {typed!r}. There is: {', '.join(KNOWN)}.")
        out[mine.strip().lower()] = means
    return out


class FilmRead(BaseModel):
    """A chart read in: the snaps, and how each column and row was taken."""
    game: str = "Film"
    snaps: list[FilmSnap] = []
    used: dict[str, str] = {}          # field -> the heading it was read from
    ignored: list[str] = []            # headings this doesn't use
    skipped: int = 0                   # rows left out
    unknown: dict[str, int] = {}       # coverages it doesn't know, and how many snaps
    notes: list[str] = []

    def text(self) -> str:
        n = len(self.snaps)
        out = f"{n} snap{'' if n == 1 else 's'} read"
        if self.skipped:
            out += (f", {self.skipped} row{'' if self.skipped == 1 else 's'} left out "
                    "(kicks, their offense, or nothing charted on defense)")
        return out + "."


def _number(text: str) -> Optional[float]:
    """"7", "7.0", "7+", "inches", or the middle of "4-6"; None for anything else."""
    if text.strip().lower() in ("inches", "inch", "in"):
        return 0
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(?:(?:-|–|to)\s*(\d+(?:\.\d+)?))?\s*\+?", text.strip().lower())
    if not m:
        return None
    low = float(m.group(1))
    return math.ceil((low + float(m.group(2))) / 2) if m.group(2) else low


def _down(text: str) -> Optional[int]:
    m = re.match(r"\s*([1-4])(?:st|nd|rd|th|\.0)?\s*$", text.lower())
    return int(m.group(1)) if m else None


def _down_and_distance(text: str) -> tuple[Optional[int], Optional[float]]:
    m = re.match(r"\s*([1-4])\s*(?:st|nd|rd|th)?\s*(?:&|and|/|,|-)\s*(.*)$", text.lower())
    return (int(m.group(1)), _number(m.group(2))) if m else (None, None)


def _hash(text: str) -> Optional[Hash]:
    return {"l": Hash.LEFT, "r": Hash.RIGHT, "m": Hash.MIDDLE, "c": Hash.MIDDLE}.get(text.strip().lower()[:1])


def _spots(values: list[str], flip: bool) -> tuple[list[Optional[int]], Optional[str]]:
    """
    Yard lines as yards to the goal the offense is going to. Charts write them
    with a minus for the offense's own side, as "own 25", or as yards to the
    goal. A plain 25 with none of those could be on either side of midfield.
    """
    found: list[tuple[Optional[str], Optional[float]]] = []
    for v in values:
        m = re.fullmatch(r"\s*(own|opp|-|\+)?\s*(\d+)(?:\.0)?\s*", v.lower())
        found.append((m.group(1), float(m.group(2))) if m else (None, None))
    signed = any(side in ("own", "opp", "-") for side, _ in found)
    to_goal = not signed and any(n is not None and n > 50 for _, n in found)
    note = None
    if signed:
        note = "A minus yard line was read as the offense's own side of the field."
    elif not to_goal and any(n not in (None, 50.0) for _, n in found):
        return [None] * len(found), ("The yard lines don't say which side of the field they are on "
                                     "(no minus for the offense's own side), so where the ball was is left out.")
    out: list[Optional[int]] = []
    for side, n in found:
        if n is None or n > (99 if to_goal else 50):
            out.append(None)
            continue
        spot = int(100 - n if side in ("own", "-") else n)
        out.append(max(1, min(99, 100 - spot if flip else spot)))
    return out, note if any(s is not None for s in out) else None


def _header(rows: list[list[str]]) -> tuple[int, dict[str, int]]:
    """The row that names the columns, and where each field is."""
    for at, row in enumerate(rows[:20]):
        where: dict[str, int] = {}
        for i, cell in enumerate(row):
            field = column(cell)
            if field is not None and field not in where:
                where[field] = i
        if len(where) >= 2 and ("down" in where or "dd" in where):
            return at, where
    raise ValueError("No column for the down. The first row should name the columns, "
                     "such as DN, DIST, DEF FRONT, COVERAGE and BLITZ.")


def _rows(text: str) -> list[list[str]]:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [line for line in text.split("\n") if line.strip()]
    if not lines:
        raise ValueError("The file is empty.")
    widest = max(lines[:20], key=lambda line: max(line.count(d) for d in ",\t;"))
    mark = max(",\t;", key=widest.count)
    try:
        return [[cell.strip() for cell in row] for row in csv.reader(io.StringIO(text), delimiter=mark)
                if any(cell.strip() for cell in row)]
    except csv.Error as e:
        raise ValueError("That isn't a chart this can read. Save it as .csv or .xlsx.") from e


def read(text: str, game: str = "Film", odk: Optional[str] = None,
         words: Optional[dict[str, str]] = None, flip_field: bool = False) -> FilmRead:
    """
    A chart as text, separated by commas, tabs or semicolons.

    `game` names it. `odk` picks whose snaps to read when the chart marks both
    ("D" unless said). `words` maps a staff's own coverage names, and
    `flip_field` reads yard lines written from the defense's side.
    """
    return _asked(_read(_rows(text), game, odk, words, flip_field))


def _read(rows: list[list[str]], game: str, odk: Optional[str],
          words: Optional[dict[str, str]], flip_field: bool) -> FilmRead:
    if not rows:
        raise ValueError("The file is empty.")
    words = _meanings(words)
    at, where = _header(rows)
    if not {"coverage", "front", "blitz", "rushers"} & set(where):
        raise ValueError("Nothing on the defense: the chart needs a coverage, a front or a blitz column.")
    heads = rows[at]
    out = FilmRead(game=game, used={f: heads[i] for f, i in where.items()},
                   ignored=[h for i, h in enumerate(heads) if h and i not in where.values()])

    def cell(row: list[str], field: str) -> str:
        i = where.get(field)
        return row[i].strip() if i is not None and i < len(row) else ""

    def said(row: list[str], field: str) -> str:
        text = cell(row, field)
        return "" if text.lower() in _BLANK else text

    kept: list[tuple[str, list[str], int, Optional[float]]] = []
    for row in rows[at + 1:]:
        side = cell(row, "odk").upper()[:1]
        down, distance = _down_and_distance(cell(row, "dd")) if "dd" in where else (None, None)
        down = down or _down(cell(row, "down"))
        distance = distance if distance is not None else _number(cell(row, "distance"))
        charted = any(said(row, f) for f in ("coverage", "front", "blitz", "rushers"))
        if side in ("K", "S") or down is None or not charted:
            out.skipped += 1
            continue
        kept.append((side, row, down, distance))

    sides = Counter(side for side, *_ in kept if side)
    want = (odk or "").upper()[:1] or ("D" if sides["D"] else "O" if sides["O"] else "")
    left = [k for k in kept if k[0] and want and k[0] != want]
    if left:
        kept = [k for k in kept if k not in left]
        out.skipped += len(left)
        out.notes.append(f"{len(left)} marked {left[0][0]} left out: those are snaps against the other defense.")

    spots, note = _spots([cell(row, "yard_line") for _, row, *_ in kept], flip_field) \
        if "yard_line" in where else ([None] * len(kept), None)
    if note:
        out.notes.append(note)
    counting = _counting([cell(row, "blitz") for _, row, *_ in kept]) if "blitz" in where else None
    if counting in ("blitzed", "rushed"):
        out.notes.append(f"{out.used['blitz']} was read as how many {counting}: "
                         f"{1 if counting == 'blitzed' else 5} or more is a pressure.")
    spelled: dict[tuple[str, str], str] = {}

    def once(field: str, text: Optional[str]) -> Optional[str]:
        """The way a name was first typed: "SAM FIRE" after "Sam Fire" is the same one."""
        return spelled.setdefault((field, text.lower()), text) if text else None

    for (_, row, down, distance), spot in zip(kept, spots):
        if distance is None and re.search(r"\bg(oal)?\s*$", f"{cell(row, 'dd')} {cell(row, 'distance')}".lower()):
            distance = spot if spot is not None and spot <= 10 else None      # as far as the ball is
        distance = max(1, distance) if distance is not None else None
        blitz, name, rushers = _pressure(cell(row, "blitz"), cell(row, "rushers"), counting)
        coverage = once("coverage", coverage_name(cell(row, "coverage"), words))
        if coverage is not None and coverage not in KNOWN:
            out.unknown[coverage] = out.unknown.get(coverage, 0) + 1
        out.snaps.append(FilmSnap(
            down=down, distance=distance, yard_line=spot, hash_mark=_hash(cell(row, "hash")),
            formation=once("formation", said(row, "formation")), personnel=said(row, "personnel") or None,
            front=once("front", said(row, "front")), coverage=coverage, blitz=blitz,
            pressure=once("pressure", name),
            rushers=rushers, game=game))
    if not out.snaps:
        raise ValueError("No snaps to read: every row is a kick, has no down, or has nothing charted on defense.")
    return out


def _asked(out: FilmRead) -> FilmRead:
    """The chart, with a note of the coverages somebody has to explain."""
    if out.unknown:
        names = ", ".join(f"{k} ({n})" for k, n in out.unknown.items())
        out.notes.append(f"Counted, but not a coverage the planner knows: {names}.")
    return out


def _counting(values: list[str]) -> str:
    """
    What the plain numbers in a blitz column are, going by all of them: a
    "flag" (0 and 1), how many "blitzed" (mostly ones and twos), or how many
    "rushed" (mostly fours, or threes for a three-man front).
    """
    said = Counter(int(n) for n in map(_number, values) if n)
    if not said or set(said) == {1}:
        return "flag"
    return "rushed" if max(said, key=lambda n: (said[n], n)) >= 3 else "blitzed"


def _how_many(text: str) -> Optional[int]:
    """The 4 in "4 man rush", "Base 4" and "Rush 4, drop 7"; None for a name, like "Fire 3"."""
    words = re.findall(r"[a-z]+|\d+", re.sub(r"\bdrop\w*\s+\d+", "", text.lower()))
    numbers = [w for w in words if w.isdigit()]
    if len(numbers) != 1 or len(words) < 2 or not set(words) - set(numbers) <= _RUSHING:
        return None
    return int(numbers[0])


def _pressure(text: str, count: str, counting: Optional[str]
              ) -> tuple[Optional[bool], Optional[str], Optional[int]]:
    """Whether they came, what it was called, and how many rushed. A blank in a
    blitz column is a snap they didn't; with no column (`counting` is None)
    nothing is known unless the rushers were counted."""
    n = _number(count)
    rushers = int(n) if n else None
    if counting is None:
        return (None if rushers is None else rushers >= 5), None, rushers
    low, came = text.lower(), False
    number = _number(low)
    if number is not None and counting != "rushed":
        came = number > 0
    elif number is not None or _how_many(low) is not None:
        rushers = int(number if number is not None else _how_many(low)) or rushers
    elif low not in _BLANK and low not in _NO and not re.match(r"non?\b", low):
        return True, None if low in _YES else text, rushers
    return came or bool(rushers and rushers >= 5), None, rushers


# ── files ────────────────────────────────────────────────────────────────────

_SHEET = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_LINK = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
_BIGGEST = 64 * 1024 * 1024
_COLUMNS_IN_EXCEL = 16_384


class _TooBig(ValueError):
    pass


def _xml(z: zipfile.ZipFile, name: str) -> ElementTree.Element:
    if z.getinfo(name).file_size > _BIGGEST:
        raise _TooBig("That workbook is too big to read. Save the chart on its own as .csv.")
    data = z.read(name)
    if b"<!DOCTYPE" in data[:1024]:                   # a workbook never has one
        raise ValueError(name)
    return ElementTree.fromstring(data)


def _sheets(z: zipfile.ZipFile) -> list[tuple[str, str]]:
    """The name on each tab and the file it is in, in the order the tabs are in."""
    there = [n for n in z.namelist() if re.fullmatch(r"xl/worksheets/[^/]+\.xml", n)]
    if {"xl/workbook.xml", "xl/_rels/workbook.xml.rels"} <= set(z.namelist()):
        target = {r.get("Id"): r.get("Target") or "" for r in _xml(z, "xl/_rels/workbook.xml.rels")}
        named = []
        for sheet in _xml(z, "xl/workbook.xml").iter(f"{_SHEET}sheet"):
            to = target.get(sheet.get(_LINK), "")
            named.append((sheet.get("name") or "", to[1:] if to.startswith("/") else f"xl/{to}"))
        if any(file in there for _, file in named):
            return [(name, file) for name, file in named if file in there]
    there.sort(key=lambda n: int(re.sub(r"\D", "", n) or 0))
    return [(f"Sheet {i}", file) for i, file in enumerate(there, 1)]


def _workbook(data: bytes) -> list[tuple[str, list[list[str]]]]:
    """Each tab of an .xlsx: its name, and its rows as text."""
    out = []
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        shared = ["".join(t.text or "" for t in si.iter(f"{_SHEET}t"))
                  for si in _xml(z, "xl/sharedStrings.xml").iter(f"{_SHEET}si")] \
            if "xl/sharedStrings.xml" in z.namelist() else []
        for tab, file in _sheets(z):
            rows = []
            for row in _xml(z, file).iter(f"{_SHEET}row"):
                cells: list[str] = []
                for c in row.iter(f"{_SHEET}c"):
                    letters = re.match(r"[A-Z]+", c.get("r") or "")
                    at = len(cells)
                    if letters:
                        at = 0
                        for ch in letters.group(0):
                            at = at * 26 + ord(ch) - 64
                        at -= 1
                    if at >= _COLUMNS_IN_EXCEL:
                        raise IndexError(at)
                    value = c.findtext(f"{_SHEET}v") or ""
                    if c.get("t") == "s":
                        value = shared[int(value) if value.isdecimal() else len(shared)]
                    elif c.get("t") == "inlineStr":
                        value = "".join(t.text or "" for t in c.iter(f"{_SHEET}t"))
                    cells += [""] * (at - len(cells) + 1)
                    cells[at] = value.strip()
                if any(cells):
                    rows.append(cells)
            out.append((tab, rows))
        if not out:
            raise LookupError("no sheets")
        return out
    except _TooBig:
        raise
    except (ValueError, zipfile.BadZipFile, zlib.error, ElementTree.ParseError, LookupError,
            RuntimeError, EOFError, OSError) as e:      # damaged, or locked with a password
        raise ValueError("That isn't an Excel workbook this can read. Save it as .csv.") from e


def _repeats(charts: dict[str, list[list[str]]]) -> dict[str, str]:
    """
    Tabs whose every row is on another tab, and which one: a full chart with a
    copy filtered to third downs would count those snaps twice.
    """
    def lines(rows: list[list[str]]) -> Counter:
        return Counter(tuple(" ".join(row).split()) for row in rows[_header(rows)[0] + 1:])

    left, all_of = {}, {tab: lines(rows) for tab, rows in charts.items()}
    for tab in sorted(reversed(charts), key=lambda t: all_of[t].total()):      # of two the same, the first stays
        on = next((other for other in charts if other != tab and other not in left
                   and all_of[tab] <= all_of[other]), None)
        if on is not None:
            left[tab] = on
    return left


def _read_tabs(tabs: list[tuple[str, list[list[str]]]], game: str, *how) -> FilmRead:
    """Every tab with a chart on it, each as its own game when there are several."""
    read_, blank, why = {}, [], None
    for tab, rows in tabs:
        if not rows:
            continue
        try:
            read_[tab] = _read(rows, game, *how)
        except ValueError as e:
            blank.append(tab)
            why = why or e
    if not read_:
        raise why or ValueError("The file is empty.")
    copies = _repeats({tab: rows for tab, rows in tabs if tab in read_})
    charts = {tab: got for tab, got in read_.items() if tab not in copies}
    about = [f"{tab} left out: its rows are all on {on}." for tab, on in copies.items()]
    if blank:
        about.append(f"No chart to read on {_and(blank)}.")
    if len(charts) == 1:
        out = next(iter(charts.values()))
        out.notes += about
        return out
    out = FilmRead(game=game, notes=[f"From {len(charts)} tabs: "
                                     f"{_and([f'{tab} ({len(got.snaps)})' for tab, got in charts.items()])}.", *about])
    unknown: Counter = Counter()
    for tab, got in charts.items():
        out.snaps += [s.model_copy(update={"game": f"{game} - {tab}"}) for s in got.snaps]
        out.used = {**got.used, **out.used}
        out.ignored += [h for h in got.ignored if h not in out.ignored]
        out.skipped += got.skipped
        unknown.update(got.unknown)
        for note in got.notes:
            every = all(note in other.notes for other in charts.values())
            said = note if every else f"{tab}: {note}"
            if said not in out.notes:
                out.notes.append(said)
    out.unknown = dict(unknown)
    return out


def read_bytes(name: str, data: bytes, **kw) -> FilmRead:
    """A chart from a file's contents: .xlsx, or text in any usual encoding. A
    workbook's tabs are each a game, when more than one has a chart on it."""
    kw.setdefault("game", os.path.splitext(os.path.basename(name))[0] or "Film")
    if data[:4] == b"PK\x03\x04":
        return _asked(_read_tabs(_workbook(data), kw["game"], kw.get("odk"), kw.get("words"),
                                 kw.get("flip_field", False)))
    if data[:4] == b"\xd0\xcf\x11\xe0":
        raise ValueError("That is an old Excel file. Save it as .xlsx or .csv and try again.")
    for encoding in ("utf-16",) if data[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "cp1252"):
        try:
            return read(data.decode(encoding), **kw)
        except UnicodeDecodeError:
            continue
    raise ValueError("That isn't a chart this can read. Save it as .csv or .xlsx.")


def load(path: str, **kw) -> FilmRead:
    """A chart file, named for the file unless `game` says otherwise."""
    with open(path, "rb") as fh:
        return read_bytes(path, fh.read(), **kw)


# ── keeping it with the book ─────────────────────────────────────────────────

def _with_film(book: Playbook, film: list[FilmSnap]) -> Playbook:
    plan = book.game_plan or GamePlan()
    return book.model_copy(update={"game_plan": plan.model_copy(update={"film": film})})


def add(book: Playbook, got: FilmRead) -> tuple[Playbook, int]:
    """The book with a chart added, and how many snaps. The same game read
    again replaces what was there for it."""
    again = {got.game, *(s.game for s in got.snaps)}
    kept = [s for s in (book.game_plan.film if book.game_plan else []) if s.game not in again]
    return _with_film(book, kept + got.snaps), len(got.snaps)


def replaces(book: Playbook, got: FilmRead) -> Optional[str]:
    """What to say when adding a chart takes the place of a different one of
    the same name; None when it doesn't, or when it is the same film again."""
    def by_game(snaps: list[FilmSnap]) -> dict[Optional[str], list[FilmSnap]]:
        out: dict[Optional[str], list[FilmSnap]] = {}
        for s in snaps:
            out.setdefault(s.game, []).append(s)
        return out

    new = by_game(got.snaps)
    gone = [f"{game} ({len(old)} snap{'' if len(old) == 1 else 's'})"
            for game, old in by_game(book.game_plan.film if book.game_plan else []).items()
            if game in new and new[game] != old]
    if not gone:
        return None
    return (f"This took the place of the chart{'' if len(gone) == 1 else 's'} already called {_and(gone)}. "
            "To keep both, give one another name.")


def remove(book: Playbook, game: str) -> Playbook:
    return _with_film(book, [s for s in (book.game_plan.film if book.game_plan else []) if s.game != game])


def games(book: Playbook) -> list[tuple[str, int]]:
    """Each game charted and its snaps, in the order they were added."""
    return list(Counter(s.game or "Film" for s in (book.game_plan.film if book.game_plan else [])).items())


def unknown(book: Playbook) -> dict[str, int]:
    """The coverages on film the planner has no answers for, and how many snaps of each."""
    return dict(Counter(s.coverage for s in (book.game_plan.film if book.game_plan else [])
                        if s.coverage and s.coverage not in KNOWN).most_common())


def translate(book: Playbook, words: dict[str, str]) -> Playbook:
    """The book with a staff's own names for coverages read as what they mean:
    {"Bronco": "Cover 4"}."""
    means = _meanings(words)
    return _with_film(book, [
        s.model_copy(update={"coverage": means[s.coverage.lower()]})
        if s.coverage and s.coverage.lower() in means else s
        for s in (book.game_plan.film if book.game_plan else [])])


# ── what they do ─────────────────────────────────────────────────────────────

class Share(BaseModel):
    name: str
    n: int
    of: int

    @property
    def rate(self) -> float:
        return self.n / self.of if self.of else 0.0

    def text(self) -> str:
        return f"{self.n} of {self.of}"

    def times(self) -> str:
        """"8 times in 10", inside a longer sentence."""
        return f"{self.n} time{'' if self.n == 1 else 's'} in {self.of}"


class Threat(BaseModel):
    """Pressure they come with often enough to plan for."""
    share: Share
    says: str                          # after "they": "bring pressure", "have played Cover 0"
    kinds: list[str] = []              # the stock pressures it is (`pressure.STOCK`); empty for any


class Row(BaseModel):
    """One part of the call sheet: what they have done there."""
    label: str                         # "3rd & 7+"
    where: str                         # "on 3rd & 7+"
    snaps: int
    coverages: list[Share] = []        # most first, of the snaps with a coverage charted
    fronts: list[Share] = []
    blitz: Optional[Share] = None      # None when it wasn't charted
    pressures: list[Share] = []        # by name, of the snaps they came
    answers: list[str] = []            # your calls here that beat what they play most (`report`)

    def calls(self, at_least: float, known: bool = True) -> list[Share]:
        """The coverages they play here this often, on enough snaps to say so."""
        return [s for s in self.coverages if s.of >= MIN_SNAPS and s.rate >= at_least
                and (s.name in KNOWN or not known)]

    def mix(self, most: int = 3) -> str:
        """"Cover 1 80%, Cover 3 20%"."""
        return ", ".join(f"{s.name} {round(100 * s.rate)}%" for s in self.coverages[:most])

    def named(self, most: int = 3) -> str:
        """"Sam Fire (5), Whip (2)": the pressures charted by name."""
        return ", ".join(f"{s.name} ({s.n})" for s in self.pressures[:most])

    @property
    def comes(self) -> bool:
        """Whether they bring pressure here often enough to plan for."""
        return self.blitz is not None and self.blitz.of >= MIN_SNAPS and self.blitz.rate >= PRESSURE

    @property
    def threat(self) -> Optional[Threat]:
        """The pressure to plan for here, from the blitz column or from the
        coverages that are pressures, whichever they do more. A chart can say
        Cover 0 and have no blitz column, or leave it blank."""
        named = [s for s in self.coverages if s.name.lower() in LOOKS]
        n, of = sum(s.n for s in named), named[0].of if named else 0
        if of >= MIN_SNAPS and n / of >= PRESSURE and not (self.comes and self.blitz.rate >= n / of):
            return Threat(share=Share(name="Pressure", n=n, of=of),
                          says=f"have played {or_list([s.name for s in named])}",
                          kinds=[LOOKS[s.name.lower()] for s in named])
        return Threat(share=self.blitz, says="bring pressure") if self.comes else None

    @property
    def lead(self) -> str:
        """The situation at the start of a sentence: "On 3rd & 7+", "Backed up"."""
        return self.where[0].upper() + self.where[1:]

    def text(self) -> str:
        """"On 3rd & 7+ they have played Cover 1 on 8 of 10 and Cover 3 on 2, with pressure on 6."."""
        lead, came = self.lead, self.blitz
        if not self.coverages:
            if came is None:
                return f"{lead} they have shown {self.fronts[0].name} on {self.fronts[0].text()}." \
                    if self.fronts else f"{lead} nothing is charted."
            return f"{lead} they have brought pressure on {came.text()}."
        said = f"{self.coverages[0].name} on {self.coverages[0].text()}"
        if len(self.coverages) > 1:
            said += f" and {self.coverages[1].name} on {self.coverages[1].n}"
        if came is not None:
            of = "" if came.of == self.coverages[0].of else f" of {came.of}"
            said += f", with pressure on {came.n}{of}" if came.n else ", with no pressure"
        return f"{lead} they have played {said}."


class FilmReport(BaseModel):
    snaps: int = 0
    games: list[str] = []
    rows: list[Row] = []               # every snap first, then the call sheet's sections
    notes: list[str] = []


def _shares(names: list[Optional[str]]) -> list[Share]:
    said = [n for n in names if n]
    return [Share(name=name, n=n, of=len(said)) for name, n in
            sorted(Counter(said).items(), key=lambda x: (-x[1], x[0]))]


def _row(label: str, where: str, snaps: list[FilmSnap]) -> Row:
    charted = [s for s in snaps if s.blitz is not None]
    came = [s for s in charted if s.blitz]
    return Row(label=label, where=where, snaps=len(snaps),
               coverages=_shares([s.coverage for s in snaps]), fronts=_shares([s.front for s in snaps]),
               blitz=Share(name="Pressure", n=len(came), of=len(charted)) if charted else None,
               pressures=_shares([s.pressure for s in came]))


def _sections(plan: GamePlan) -> list[tuple[PlanSection, str]]:
    """The parts of the call sheet a chart can speak to, and how each is said."""
    from .scout import FIELD_WORDS
    return [(s, f"on {s.title}" if s.when.kind == "down" else FIELD_WORDS.get(s.title, f"in {s.title}"))
            for s in plan.sections or DEFAULT_SECTIONS if s.when.kind in ("down", "zone")]


def _in(section: PlanSection, s: FilmSnap) -> bool:
    return section.when.matches(s.down, s.distance, s.yard_line,
                                s.hash_mark.value if s.hash_mark else None, None)


def rows(plan: GamePlan) -> list[Row]:
    """What they do overall and in each section of the call sheet they were charted in."""
    if not plan.film:
        return []
    out = [_row("Every snap", "on film", plan.film)]
    for section, where in _sections(plan):
        snaps = [s for s in plan.film if _in(section, s)]
        if snaps:
            out.append(_row(section.title, where, snaps))
    return out


def _stands_out(here: Share, usual: float) -> bool:
    return here.rate - usual >= STANDS_OUT and here.n - usual * here.of >= EXTRA


def report(book: Playbook) -> FilmReport:
    """What the other defense does, by situation, what stands out, and which of
    the book's calls for each situation beat what they play there most."""
    from .planner import built_for, sections
    plan = book.game_plan or GamePlan()
    found = rows(plan)
    if not found:
        return FilmReport()
    by_id = {p.id: p for p in book.plays}
    called = {section.title: ids for section, ids in sections(book)}
    for row in found[1:]:
        for s in row.calls(MOSTLY)[:1]:
            row.answers = [by_id[i].call for i in called.get(row.label, [])
                           if built_for(by_id[i], s.name)]
    whole, notes = found[0], []
    base = whole.calls(0.4, known=False)
    if base:
        notes.append(f"{base[0].name} is what they play most: {base[0].text()}.")
    usual = {s.name: s.rate for s in whole.coverages}
    for row in found[1:]:
        for s in row.calls(0.6, known=False)[:1]:
            if _stands_out(s, usual.get(s.name, 0)):
                notes.append(f"{row.lead} they have played {s.name} on {s.text()}.")
        if row.comes and _stands_out(row.blitz, whole.blitz.rate):
            notes.append(f"They bring pressure {row.where}: {row.blitz.text()}, "
                         f"against {whole.blitz.text()} overall.")
    return FilmReport(snaps=whole.snaps, games=[g for g, _ in games(book)], rows=found, notes=notes)


def expect(book: Playbook, state: DriveState) -> Optional[Row]:
    """
    What to expect from them here: this part of the field when it is charted
    enough, else this down and distance, else everything on film.
    """
    plan = book.game_plan or GamePlan()
    if not plan.film or state.over:
        return None
    here = [(s, where) for s, where in _sections(plan) if s.when.matches(
        state.down, state.distance, state.yard_line,
        state.hash_mark.value if state.hash_mark else None, None)]
    here.sort(key=lambda x: x[0].when.kind != "zone")
    for section, where in here:
        snaps = [s for s in plan.film if _in(section, s)]
        if len(snaps) >= MIN_SNAPS:
            return _row(section.title, where, snaps)
    return _row("Every snap", "on film", plan.film) if len(plan.film) >= MIN_SNAPS else None


__all__ = ["FilmSnap", "FilmRead", "FilmReport", "Row", "Share", "Threat", "read", "read_bytes", "load",
           "add", "replaces", "remove", "games", "unknown", "translate", "report", "rows", "expect", "column", "coverage_name",
           "KNOWN", "MIN_SNAPS"]
