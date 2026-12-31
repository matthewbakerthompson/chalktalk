"""
Opponent film: reading a charted breakdown whatever its columns are called,
what the other defense does by situation, and what the planner does with it.
"""
import io
import zipfile

import pytest

from chalktalk import film as FM
from chalktalk import planner as P
from chalktalk.catalog import passing, playaction, running, screens
from chalktalk.models import DriveState, GamePlan, Playbook
from chalktalk.models import situation as S
from chalktalk.models.situation import Hash

CHART = """PLAY #,ODK,DN,DIST,HASH,YARD LN,OFF FORM,PERSONNEL,DEF FRONT,COVERAGE,BLITZ
1,D,1,10,L,-25,Trips,11,4-2,3,
2,D,2,6,R,-29,Doubles,11,4-2,Cover 3,
3,D,3,7,M,-28,Empty,10,3-3,C1,Mike A
4,K,4,7,M,-28,,,,,
5,O,1,10,L,40,Spread,11,,,
6,D,1,10,R,18,Trips,11,4-2,quarters,No
"""


def read(text, **kw):
    return FM.read(text, **kw)


# ── reading a chart ──────────────────────────────────────────────────────────

def test_a_chart_reads_into_snaps():
    got = read(CHART)
    assert len(got.snaps) == 4
    first, _, third, last = got.snaps
    assert (first.down, first.distance, first.yard_line, first.hash_mark) == (1, 10, 75, Hash.LEFT)
    assert (first.formation, first.personnel, first.front) == ("Trips", "11", "4-2")
    assert (first.coverage, first.blitz, first.pressure) == ("Cover 3", False, None)
    assert (third.coverage, third.blitz, third.pressure) == ("Cover 1", True, "Mike A")
    assert (last.yard_line, last.coverage, last.blitz) == (18, "Cover 4", False)


def test_it_says_what_it_used_and_what_it_left_out():
    got = read(CHART)
    assert got.used == {"down": "DN", "distance": "DIST", "hash": "HASH", "yard_line": "YARD LN",
                        "formation": "OFF FORM", "personnel": "PERSONNEL", "front": "DEF FRONT",
                        "coverage": "COVERAGE", "blitz": "BLITZ", "odk": "ODK"}
    assert got.ignored == ["PLAY #"]
    assert got.skipped == 2
    assert got.text() == ("4 snaps read, 2 rows left out (kicks, their offense, or nothing charted "
                          "on defense).")


@pytest.mark.parametrize("header, field", [
    ("Down", "down"), ("dn", "down"), ("To Go", "distance"), ("Dist.", "distance"),
    ("Cov", "coverage"), ("Def Coverage", "coverage"), ("CVG", "coverage"),
    ("Pressure", "blitz"), ("Blitz Name", "blitz"), ("Rushers", "rushers"), ("# Rush", "rushers"),
    ("Front", "front"), ("Def. Front", "front"), ("Off Pers", "personnel"), ("Yd Line", "yard_line"),
    ("Hash Mark", "hash"), ("Off Formation", "formation"),
])
def test_teams_name_their_columns_their_own_way(header, field):
    assert FM.column(header) == field


def test_down_and_distance_can_share_a_column():
    got = read("D&D,Cov,Blitz\n3rd & 7,1,Yes\n2 & 4-6,3,\n1st and 10,2,\n")
    assert [(s.down, s.distance) for s in got.snaps] == [(3, 7), (2, 5), (1, 10)]


def test_goal_and_inches_are_distances_too():
    got = read("DN,DIST,COV,YARD LN\n1,Goal,0,8\n2,G,0,-3\n4,0,0,30\n3,inches,0,30\n1,& goal,0,\n")
    assert [s.distance for s in got.snaps] == [8, None, 1, 1, None]
    assert read("D&D,COV,YARD LN\n1 & G,0,own 40\n1st & Goal,0,opp 6\n").snaps[1].distance == 6


@pytest.mark.parametrize("text, name", [
    ("3", "Cover 3"), ("C3", "Cover 3"), ("Cov. 3", "Cover 3"), ("COVER 3", "Cover 3"), ("3.0", "Cover 3"),
    ("Cover 3 Sky", "Cover 3"), ("3 Buzz", "Cover 3"), ("1", "Cover 1"), ("Man Free", "Cover 1"),
    ("MF", "Cover 1"), ("0", "Cover 0"), ("Zero", "Cover 0"), ("Quarters", "Cover 4"), ("4", "Cover 4"),
    ("2", "Cover 2"), ("2 Man", "Cover 2 Man"), ("2-Man", "Cover 2 Man"), ("Cover 2 Man", "Cover 2 Man"),
    ("Tampa", "Tampa 2"), ("Tampa 2", "Tampa 2"), ("6", "Cover 6"), ("Fire Zone", "3 Under 3 Deep"),
    ("  palms ", "Palms"), ("Bronco", "Bronco"), ("88", "88"), ("", None), ("-", None), ("n/a", None),
])
def test_a_coverage_reads_the_way_coaches_type_it(text, name):
    assert FM.coverage_name(text) == name


def test_a_staffs_own_word_for_a_coverage():
    got = read("DN,DIST,COVERAGE\n1,10,Bronco\n1,10,3\n", words={"bronco": "Cover 4"})
    assert [s.coverage for s in got.snaps] == ["Cover 4", "Cover 3"]
    unknown = read("DN,DIST,COVERAGE\n1,10,Bronco\n2,5,Bronco\n1,10,3\n")
    assert unknown.unknown == {"Bronco": 2}


def test_blitz_columns_come_in_every_kind():
    got = read("DN,DIST,COV,BLITZ\n1,10,3,\n1,10,3,N\n1,10,3,none\n1,10,1,Y\n1,10,1,X\n1,10,1,Sam Fire\n1,10,1,6\n1,10,3,4\n")
    assert [s.blitz for s in got.snaps] == [False, False, False, True, True, True, True, False]
    assert [s.pressure for s in got.snaps if s.pressure] == ["Sam Fire"]
    assert [s.rushers for s in got.snaps if s.rushers] == [6, 4]
    # A count of rushers is enough: five or more is a pressure.
    assert [s.blitz for s in read("DN,DIST,RUSHERS\n1,10,4\n3,8,5\n").snaps] == [False, True]
    # With no such column nothing is claimed either way.
    assert [s.blitz for s in read("DN,DIST,COV\n1,10,3\n").snaps] == [None]


def test_a_spot_is_kept_only_when_the_side_of_the_field_is_clear():
    signed = read("DN,DIST,COV,YARD LN\n1,10,3,-25\n1,10,3,25\n1,10,3,50\n")
    assert [s.yard_line for s in signed.snaps] == [75, 25, 50]
    # Yards to the goal, 1 to 99.
    assert [s.yard_line for s in read("DN,DIST,COV,YARD LN\n1,10,3,75\n1,10,3,25\n").snaps] == [75, 25]
    # A plain 25 could be either side.
    plain = read("DN,DIST,COV,YARD LN\n1,10,3,25\n1,10,3,40\n")
    assert [s.yard_line for s in plain.snaps] == [None, None]
    assert any("which side of the field" in n for n in plain.notes)
    words = read("DN,DIST,COV,YARD LN\n1,10,3,own 25\n1,10,3,Opp 12\n")
    assert [s.yard_line for s in words.snaps] == [75, 12]


def test_whose_snaps_they_are():
    both = "ODK,DN,DIST,COVERAGE\nD,1,10,3\nD,2,5,3\nO,1,10,1\nK,4,3,\n"
    got = read(both)
    assert [s.coverage for s in got.snaps] == ["Cover 3", "Cover 3"]
    assert any("1 marked O" in n for n in got.notes)
    assert [s.coverage for s in read(both, odk="O").snaps] == ["Cover 1"]
    # A chart kept from the offense's side marks every row O: those are the snaps.
    assert len(read("ODK,DN,DIST,COVERAGE\nO,1,10,3\nO,2,5,1\n").snaps) == 2


def test_other_ways_a_file_arrives():
    tabs = CHART.replace(",", "\t")
    semis = CHART.replace(",", ";")
    assert read(tabs).snaps == read(semis).snaps == read(CHART).snaps
    # A title line above the headers, and blank lines.
    assert read("Central at Owls\n\n" + CHART).snaps == read(CHART).snaps
    for encoding in ("utf-8-sig", "utf-16", "cp1252"):
        assert FM.read_bytes("Film.csv", CHART.encode(encoding)).snaps == read(CHART).snaps


def _xlsx(rows) -> bytes:
    """A small workbook the way Excel writes one: shared strings, numbers, and gaps."""
    strings, cells = [], []
    for r, row in enumerate(rows, 1):
        out = []
        for c, value in enumerate(row):
            ref = f"{chr(65 + c)}{r}"
            if value in ("", None):
                continue
            if isinstance(value, (int, float)):
                out.append(f'<c r="{ref}"><v>{value}</v></c>')
            else:
                if value not in strings:
                    strings.append(value)
                out.append(f'<c r="{ref}" t="s"><v>{strings.index(value)}</v></c>')
        cells.append(f'<row r="{r}">{"".join(out)}</row>')
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("xl/worksheets/sheet1.xml", f'<worksheet {ns}><sheetData>{"".join(cells)}</sheetData></worksheet>')
        z.writestr("xl/sharedStrings.xml", f'<sst {ns}>' + "".join(
            f"<si><t>{s.replace('&', '&amp;')}</t></si>" for s in strings) + "</sst>")
    return buffer.getvalue()


def test_an_excel_workbook_reads_the_same(tmp_path):
    rows = [line.split(",") for line in CHART.splitlines()]
    typed = [rows[0]] + [[int(v) if v.lstrip("-").isdigit() else v for v in row] for row in rows[1:]]
    path = tmp_path / "central.xlsx"
    path.write_bytes(_xlsx(typed))
    got = FM.load(str(path))
    assert [s.model_dump(exclude={"game"}) for s in got.snaps] == \
        [s.model_dump(exclude={"game"}) for s in read(CHART).snaps]
    assert {s.game for s in got.snaps} == {"central"}


def test_blank_cells_in_a_workbook_keep_their_columns():
    got = FM.read_bytes("a.xlsx", _xlsx([["DN", "DIST", "HASH", "DEF FRONT", "COVERAGE"],
                                         [1, 10, None, None, 3], [2, 6, "L", None, 1]]))
    assert [(s.hash_mark, s.front, s.coverage) for s in got.snaps] == [
        (None, None, "Cover 3"), (Hash.LEFT, None, "Cover 1")]


def test_the_first_of_two_columns_with_the_same_meaning_is_the_one_read():
    got = read("DN,DIST,COVERAGE,COV\n1,10,3,1\n")
    assert got.snaps[0].coverage == "Cover 3"
    assert (got.used["coverage"], got.ignored) == ("COVERAGE", ["COV"])


@pytest.mark.parametrize("text, why", [
    ("", "empty"), ("just,some\nwords,here\n", "down"),
    ("DN,DIST\n1,10\n", "coverage, a front or a blitz"),
])
def test_a_file_that_isnt_a_chart_says_what_is_missing(text, why):
    with pytest.raises(ValueError, match=why):
        read(text)


def test_an_old_excel_file_is_told_what_to_do():
    with pytest.raises(ValueError, match="Save it as .xlsx or .csv"):
        FM.read_bytes("old.xls", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1rest")


# ── what they do ─────────────────────────────────────────────────────────────

def _film(*groups):
    """(down, distance, coverage, blitz, how many) into snaps."""
    return [FM.FilmSnap(down=d, distance=y, coverage=c, blitz=b, front="4-2", yard_line=60, game="g")
            for d, y, c, b, n in groups for _ in range(n)]


FILM = _film((1, 10, "Cover 3", False, 9), (1, 10, "Cover 4", False, 3),
             (2, 8, "Cover 3", False, 4), (2, 8, "Cover 1", True, 2),
             (3, 8, "Cover 1", True, 6), (3, 8, "Cover 1", False, 2), (3, 8, "Cover 3", False, 2),
             (3, 2, "Cover 1", False, 2))


def _book(film=FILM, plays=None, **plan):
    plays = plays or [
        running.inside_zone(), passing.mesh_concept().at(S.Situation(down=3, distance=8)),
        passing.smash().at(S.Situation(down=3, distance=8)),
        passing.double_slant().at(S.Situation(down=3, distance=8)),
        playaction.pa_shot().at(S.Situation(down=3, distance=8)),
        screens.rb_slip().at(S.Situation(down=3, distance=8)),
        passing.curl_flat().at(S.Situation(down=1, distance=10))]
    return Playbook(name="b", plays=plays, game_plan=GamePlan(film=list(film), **plan))


def test_the_report_counts_by_situation():
    r = FM.report(_book())
    assert r.snaps == 30
    third = next(x for x in r.rows if x.label == "3rd & 7+")
    assert third.snaps == 10
    assert [(s.name, s.n, s.of) for s in third.coverages] == [("Cover 1", 8, 10), ("Cover 3", 2, 10)]
    assert (third.blitz.n, third.blitz.of) == (6, 10)
    assert [s.name for s in third.fronts] == ["4-2"]
    assert [x.label for x in r.rows] == ["Every snap", "1st & 10", "2nd & 7+", "3rd & 1-3", "3rd & 7+"]


def test_the_notes_say_what_changes_with_the_down():
    r = FM.report(_book())
    assert "On 3rd & 7+ they have played Cover 1 on 8 of 10." in r.notes
    assert "They bring pressure on 3rd & 7+: 6 of 10, against 8 of 30 overall." in r.notes
    assert r.notes[0] == "Cover 3 is what they play most: 15 of 30."
    # Too few to say.
    assert not any("3rd & 1-3" in n for n in r.notes)


def test_a_defense_that_never_changes_gets_one_note():
    same = _film((1, 10, "Cover 3", True, 6), (3, 8, "Cover 3", True, 6))
    assert FM.report(_book(same)).notes == ["Cover 3 is what they play most: 12 of 12."]


def test_snaps_with_no_spot_or_distance_still_count_where_they_can():
    film = [FM.FilmSnap(down=3, distance=8, coverage="Cover 1") for _ in range(4)] + [
        FM.FilmSnap(down=3, coverage="Cover 1") for _ in range(2)]
    r = FM.report(_book(film))
    assert [(x.label, x.snaps) for x in r.rows] == [("Every snap", 6), ("3rd & 7+", 4)]


def test_blitz_is_counted_only_where_it_was_charted():
    film = [s.model_copy(update={"blitz": None}) for s in FILM]
    r = FM.report(_book(film))
    assert all(x.blitz is None for x in r.rows)
    assert not any("pressure" in n for n in r.notes)


def test_no_film_no_report():
    r = FM.report(_book([]))
    assert (r.snaps, r.rows, r.notes) == (0, [], [])
    assert FM.expect(_book([]), DriveState()) is None


def test_what_to_expect_here():
    e = FM.expect(_book(), DriveState(down=3, distance=9))
    assert (e.where, e.coverages[0].name, e.coverages[0].n, e.coverages[0].of) == ("on 3rd & 7+", "Cover 1", 8, 10)
    assert e.text() == "On 3rd & 7+ they have played Cover 1 on 8 of 10 and Cover 3 on 2, with pressure on 6."
    # Two snaps of 3rd & short is not enough to go on: every snap is.
    assert FM.expect(_book(), DriveState(down=3, distance=2)).where == "on film"


def test_a_part_of_the_field_with_its_own_habits_comes_first():
    red = [s.model_copy(update={"yard_line": 12, "coverage": "Cover 0", "blitz": True})
           for s in _film((1, 10, "Cover 3", False, 5))]
    e = FM.expect(_book(FILM + red), DriveState(down=1, distance=10, yard_line=15))
    assert (e.where, e.coverages[0].name) == ("in the red zone", "Cover 0")


# ── the planner ──────────────────────────────────────────────────────────────

def _why(book, state, name):
    ranked = P.suggest(book, state, [], k=len(book.plays), branches=False)
    return {r.text: r.points for s in ranked if s.name == name for r in s.reasons}


THIRD = DriveState(down=3, distance=8)


def test_the_planner_plays_the_film_when_no_look_is_set():
    book = _book()
    assert _why(book, THIRD, "Mesh Concept")["Beats Cover 1: they have played it 8 times in 10 on 3rd & 7+"] == 2
    assert not any("have played it" in t for t in _why(book, THIRD, "Smash"))
    assert _why(book, THIRD, "Double Slant")[
        "Quick game: they bring pressure 6 times in 10 on 3rd & 7+"] == 2
    assert _why(book, THIRD, book.plays[5].name)["A screen: they bring pressure 6 times in 10 on 3rd & 7+"] == 2
    assert _why(book, THIRD, book.plays[4].name)[
        "Nothing quick to throw, and they bring pressure 6 times in 10 on 3rd & 7+"] == -2


def test_what_the_coach_sees_outranks_the_film():
    book = _book()
    seen = THIRD.model_copy(update={"look": "Cover 2"})
    assert not any("they have played" in t or "they bring" in t for p in book.plays
                   for t in _why(book, seen, p.name))
    assert _why(book, seen, "Smash")["Beats Cover 2"] == 3


def test_no_film_changes_nothing():
    a = P.suggest(_book([]), THIRD, [], k=9)
    b = P.suggest(_book([]).model_copy(update={"game_plan": None}), THIRD, [], k=9)
    assert a == b


def test_the_plan_check_reads_the_film():
    plays = [passing.smash().at(S.Situation(down=3, distance=8)),
             passing.mesh_concept(), playaction.pa_shot().at(S.Situation(down=3, distance=8))]
    notes = P.check(_book(plays=plays))
    assert ("On 3rd & 7+ they have played Cover 1 on 8 of 10, and nothing you call there is "
            "built to beat it.") in notes
    # Once the film says it, the plain version of the same gap isn't repeated.
    assert not any(n.startswith("3rd & 7+ has no answer to Cover 1") for n in notes)
    assert ("On 3rd & 7+ they bring pressure on 6 of 10, and PA Shot has nothing quick to throw "
            "when a man comes free.") in notes
    # With an answer in the section it is quiet.
    assert not any("they have played" in n for n in P.check(_book()))


# ── keeping it with the book ─────────────────────────────────────────────────

def test_film_adds_up_game_by_game():
    book = _book([])
    book, first = FM.add(book, read(CHART, game="Wk 1"))
    assert first == 4 and len(book.game_plan.film) == 4
    book, _ = FM.add(book, read(CHART, game="Wk 2"))
    assert len(book.game_plan.film) == 8
    # The same game again replaces itself.
    book, _ = FM.add(book, read(CHART, game="Wk 2"))
    assert len(book.game_plan.film) == 8
    assert FM.games(book) == [("Wk 1", 4), ("Wk 2", 4)]
    assert FM.games(FM.remove(book, "Wk 1")) == [("Wk 2", 4)]


def test_film_saves_with_the_book_and_old_books_still_load():
    book, _ = FM.add(_book([]), read(CHART, game="Wk 1"))
    assert Playbook.from_json(book.to_json()) == book
    assert Playbook.model_validate({"name": "old", "plays": [], "game_plan": {"name": "Wk 1"}}).game_plan.film == []


# ── the report, printed and typed ────────────────────────────────────────────

def test_the_report_says_which_of_your_calls_beat_it():
    r = FM.report(_book())
    rows = {x.label: x for x in r.rows}
    assert rows["3rd & 7+"].answers == [passing.mesh_concept().call, passing.double_slant().call]
    assert rows["1st & 10"].answers == [passing.curl_flat().call]
    short = [passing.mesh_concept().at(S.Situation(down=3, distance=2))]
    rows = {x.label: x for x in FM.report(_book(plays=short)).rows}
    assert rows["3rd & 1-3"].answers == []          # two snaps are too few to call it theirs


def test_the_opponent_sheet_prints(tmp_path):
    from chalktalk import paper
    book = _book(name="Wk 3 vs Central", opponent="Central")
    html = paper.render("opponent", book)
    assert "Central" in html and "On 3rd &amp; 7+ they have played Cover 1 on 8 of 10." in html
    assert "Mesh Concept" in html and "Cover 3 50%" in html and html.count('class="few"') == 1 and "http" not in html.split("<body")[1]
    assert paper.info("opponent", book) == ("30 snaps from 1 game", "")
    summary, hint = paper.info("opponent", _book([]))
    assert summary == "no film yet" and "chart" in hint
    assert "No film yet" in paper.render("opponent", _book([]))


def test_what_a_chart_calls_things_is_escaped():
    from chalktalk import paper
    film = [FM.FilmSnap(down=3, distance=8, coverage="<b>Bronco</b>", front="<i>4-2</i>", blitz=True,
                        pressure="<script>x</script>", game="<u>g</u>") for _ in range(5)]
    html = paper.render("opponent", _book(film))
    assert not any(t in html for t in ("<b>Bronco", "<i>4-2", "<script>x", "<u>g"))
    assert "&lt;b&gt;Bronco" in html


def test_naming_a_coverage_after_the_fact():
    book, _ = FM.add(_book([]), read("DN,DIST,COVERAGE\n1,10,Bronco\n1,10,bronco\n2,5,3\n2,5,Whip\n"))
    assert FM.unknown(book) == {"Bronco": 2, "Whip": 1}
    named = FM.translate(book, {"BRONCO": "Cover 4"})
    assert FM.unknown(named) == {"Whip": 1}
    assert [s.coverage for s in named.game_plan.film] == ["Cover 4", "Cover 4", "Cover 3", "Whip"]


def test_one_name_typed_two_ways_is_one_name():
    got = read("DN,DIST,COVERAGE,FRONT,BLITZ\n1,10,Bronco,4-2 Over,Sam Fire\n1,10,BRONCO,4-2 OVER,SAM FIRE\n")
    assert [(s.coverage, s.front, s.pressure) for s in got.snaps] == [("Bronco", "4-2 Over", "Sam Fire")] * 2
    assert got.unknown == {"Bronco": 2}


def test_three_of_four_is_not_a_tendency_when_it_is_half_of_what_they_play():
    film = _film((1, 10, "Cover 3", False, 10), (1, 10, "Cover 4", False, 10),
                 (3, 2, "Cover 4", False, 3), (3, 2, "Cover 3", False, 1))
    assert not any("3rd & 1-3" in n for n in FM.report(_book(film)).notes)
    more = film + _film((3, 8, "Cover 1", False, 3), (3, 8, "Cover 3", False, 1))
    assert "On 3rd & 7+ they have played Cover 1 on 3 of 4." in FM.report(_book(more)).notes


def test_a_small_lean_in_a_big_sample_is_not_called_out():
    film = _film((1, 10, "Cover 3", False, 60), (1, 10, "Cover 4", False, 40),
                 (2, 8, "Cover 3", False, 21), (2, 8, "Cover 4", False, 9))
    assert FM.report(_book(film)).notes == ["Cover 3 is what they play most: 81 of 130."]


def test_any_line_ending_reads():
    for ending in ("\r\n", "\r"):
        assert FM.read_bytes("Film.csv", CHART.replace("\n", ending).encode()).snaps == read(CHART).snaps


@pytest.mark.parametrize("cell", ['<c r="ZZZZZZZ1"><v>1</v></c>', '<c r="A1" t="s"><v>9</v></c>',
                                  '<c r="A1" t="s"><v>x</v></c>', '<c/>'])
def test_a_damaged_workbook_is_refused_not_a_crash(cell):
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("xl/worksheets/sheet1.xml", f"<worksheet {ns}><sheetData><row>{cell}</row></sheetData></worksheet>")
    with pytest.raises(ValueError, match="Excel workbook this can read|file is empty"):
        FM.read_bytes("a.xlsx", buffer.getvalue())
    cut = bytearray(_xlsx([["DN", "COV"], [1, 3]]))
    cut[-10:-6] = b"\xff\xff\xff\xf0"                 # where its table of contents starts
    with pytest.raises(ValueError, match="Excel workbook this can read"):
        FM.read_bytes("a.xlsx", bytes(cut))


def test_a_zip_that_is_not_a_workbook_says_so():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("content.xml", "<x/>")                # an OpenDocument sheet, say
    with pytest.raises(ValueError, match="Excel workbook this can read"):
        FM.read_bytes("chart.ods", buffer.getvalue())


def test_a_file_that_is_not_text_is_refused():
    for data in (b"\x00" * 100, b'"' + b"a" * 200_000 + b"\nDN,COV\n1,3", b"PK\x03\x04garbage"):
        with pytest.raises(ValueError):
            FM.read_bytes("a.csv", data)


def test_a_named_pressure_and_its_count_are_told_apart():
    """"Fire 3" is a name some staffs use, so the count goes in brackets."""
    chart = "DN,DIST,COV,BLITZ\n" + "3,8,1,Fire 3\n" * 3 + "3,8,1,Whip\n" * 2 + "3,8,3,\n"
    book = Playbook(name="b", plays=[], game_plan=GamePlan(film=read(chart).snaps))
    row = FM.report(book).rows[0]
    assert row.named() == "Fire 3 (3), Whip (2)" and row.named(1) == "Fire 3 (3)"
    from chalktalk import paper
    assert "Fire 3 (3), Whip (2)" in paper.render("opponent", book)


# ── what a blitz column says ─────────────────────────────────────────────────

def _blitz(*values, head="BLITZ"):
    return read(f"DN,DIST,COV,{head}\n" + "".join(f"1,10,3,{v}\n" for v in values))


@pytest.mark.parametrize("text", ["No Pressure", "No Press", "no dog", "NO BLITZ", "No-Blitz", "Non Blitz",
                                  "None", "Base", "Base 4", "4 man", "4-Man Rush", "Rush 4", "Rush 3 Drop 8",
                                  "3 man rush", "4 rushers"])
def test_a_snap_charted_as_no_blitz_is_not_one(text):
    s = _blitz(text, "Sam Fire").snaps[0]
    assert (s.blitz, s.pressure) == (False, None)


@pytest.mark.parametrize("text, rushers, name", [
    ("5 man", 5, None), ("Rush 6", 6, None), ("Bring 5", 5, None),
    ("4 Man Pressure", None, "4 Man Pressure"),         # four, one of them from off the line
    ("Fire 3", None, "Fire 3"), ("Nickel Dog", None, "Nickel Dog"), ("Base Dog", None, "Base Dog"),
    ("Nose Loop", None, "Nose Loop"), ("Yes", None, None),
])
def test_a_blitz_is_one_whatever_it_is_called(text, rushers, name):
    s = _blitz(text, "").snaps[0]
    assert (s.blitz, s.rushers, s.pressure) == (True, rushers, name)


def test_a_number_that_says_how_many_rush():
    assert [s.rushers for s in _blitz("4 man", "Rush 3", "5 man").snaps] == [4, 3, 5]


@pytest.mark.parametrize("values, came, rushers", [
    ("1 0 0 1", "1001", None),                          # a flag
    ("1.0 0.0 0.0 1.0", "1001", None),                  # the same, written by a program
    ("0 2 2 1 0 3 0", "0111010", None),                 # how many blitzed
    ("2 2 1", "111", None),
    ("4 4 5 3 6 4", "001010", [4, 4, 5, 3, 6, 4]),      # how many rushed
    ("4 0 4 5 0", "00010", [4, None, 4, 5, None]),      # ... with a 0 where it wasn't counted
    ("3 3 3 4", "0000", [3, 3, 3, 4]),                  # a three-man front that never blitzed
])
def test_what_the_numbers_in_a_blitz_column_count(values, came, rushers):
    got = _blitz(*values.split())
    assert "".join(str(int(s.blitz)) for s in got.snaps) == came
    assert [s.rushers for s in got.snaps] == (rushers or [None] * len(got.snaps))


def test_the_chart_says_how_it_read_a_column_of_numbers():
    blitzed, rushed = _blitz(0, 2, 1, 2), _blitz(4, 4, 5)
    assert blitzed.notes == ["BLITZ was read as how many blitzed: 1 or more is a pressure."]
    assert rushed.notes == ["BLITZ was read as how many rushed: 5 or more is a pressure."]
    assert _blitz(1, 0, 1).notes == [] and _blitz("Y", "N").notes == []
    assert read("DN,DIST,COV,RUSHERS\n1,10,3,4\n1,10,3,5\n").notes == []        # the heading says so


def test_a_count_of_rushers_beside_a_blitz_column_is_kept():
    got = read("DN,DIST,COV,BLITZ,RUSHERS\n1,10,3,N,4\n1,10,3,2,6\n1,10,3,0,5\n1,10,3,1,5\n")
    assert [(s.blitz, s.rushers) for s in got.snaps] == [(False, 4), (True, 6), (True, 5), (True, 5)]


# ── coverages that are pressures, with no blitz column to say so ─────────────

def _charted(*rows, blitz=None):
    """3rd & 8 snaps: _charted((8, "0"), (2, "3")) with no blitz column."""
    head = "DN,DIST,COV" + (",BLITZ" if blitz else "")
    return read(head + "\n" + "".join(f"3,8,{cov}{',' + (blitz or {}).get(cov, '') if blitz else ''}\n" * n
                                      for n, cov in rows)).snaps


def test_charted_cover_0_is_planned_for_as_pressure():
    book = _book(_charted((8, "0"), (2, "3")))
    played = "they have played Cover 0 8 times in 10 on 3rd & 7+"
    assert _why(book, THIRD, "Double Slant")[f"Quick game: {played}"] == 2
    assert _why(book, THIRD, book.plays[5].name)[f"A screen: {played}"] == 2
    assert _why(book, THIRD, "PA Shot")[f"Nothing quick to throw, and {played}"] == -2
    assert not any("Cover 0" in t for t in _why(book, THIRD, "Inside Zone"))


def test_a_charted_fire_zone_is_checked_against_a_fire_zone():
    """PA Shot blocks up a fire zone and has no answer to an all-out blitz."""
    book = _book(_charted((8, "Fire Zone"), (2, "3")))
    assert _why(book, THIRD, "Double Slant")[
        "Quick game: they have played 3 Under 3 Deep 8 times in 10 on 3rd & 7+"] == 2
    assert not any("Nothing quick" in t for t in _why(book, THIRD, "PA Shot"))
    assert not any("PA Shot has nothing quick to throw when a man comes free" in n for n in P.check(book))


def test_two_kinds_of_pressure_add_up():
    book = _book(_charted((3, "0"), (2, "Fire Zone"), (5, "3")))
    assert _why(book, THIRD, "Double Slant")[
        "Quick game: they have played Cover 0 or 3 Under 3 Deep 5 times in 10 on 3rd & 7+"] == 2
    rare = _book(_charted((3, "0"), (7, "3")))
    assert not any(t.startswith("Quick game") for t in _why(rare, THIRD, "Double Slant"))
    few = _book(_charted((3, "0")))
    assert not any(t.startswith("Quick game") for t in _why(few, THIRD, "Double Slant"))


def test_pressure_is_counted_once_when_both_columns_say_it():
    """The bigger share is the reason, and there is only one."""
    both = _book(_charted((8, "0"), (2, "3"), blitz={"0": "Y"}))
    said = [t for t in _why(both, THIRD, "Double Slant") if t.startswith("Quick game")]
    assert said == ["Quick game: they bring pressure 8 times in 10 on 3rd & 7+"]
    blank = _book(_charted((8, "0"), (2, "3"), blitz={"3": "Y"}))        # Cover 0 with the blitz left blank
    said = [t for t in _why(blank, THIRD, "Double Slant") if t.startswith("Quick game")]
    assert said == ["Quick game: they have played Cover 0 8 times in 10 on 3rd & 7+"]


def test_the_plan_check_and_the_sheet_know_what_beats_a_charted_pressure():
    at = S.Situation(down=3, distance=8)
    film = _charted((8, "0"), (2, "3"))
    notes = P.check(_book(film, plays=[passing.four_verticals().at(at), playaction.pa_shot().at(at)]))
    assert ("On 3rd & 7+ they have played Cover 0 on 8 of 10, and nothing you call there is "
            "built to beat it.") in notes
    assert any(n.startswith("On 3rd & 7+ they have played Cover 0 on 8 of 10, and ")
               and "PA Shot" in n and n.endswith("nothing quick to throw when a man comes free.") for n in notes)
    book = _book(film)
    assert not any("built to beat it" in n for n in P.check(book))
    row = next(x for x in FM.report(book).rows if x.label == "3rd & 7+")
    calls = {p.call: p.name for p in book.plays}
    assert [calls[c] for c in row.answers] == ["Double Slant", book.plays[5].name]
    assert row.blitz is None                             # nothing is claimed about a column that isn't there


# ── a workbook with a tab per game ───────────────────────────────────────────

def _tabs(tabs, named=True) -> bytes:
    """A workbook with these tabs, its files numbered in the other order, as
    happens when tabs are dragged around in Excel."""
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    rel = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    files = {name: f"worksheets/sheet{len(tabs) - i}.xml" for i, name in enumerate(tabs)}
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        for name, text in tabs.items():
            rows = "".join("<row>" + "".join(f'<c t="inlineStr"><is><t>{cell}</t></is></c>' for cell in line.split(","))
                           + "</row>" for line in text.splitlines())
            z.writestr("xl/" + files[name], f"<worksheet {ns}><sheetData>{rows}</sheetData></worksheet>")
        if named:
            z.writestr("xl/workbook.xml", f"<workbook {ns} {rel}><sheets>" + "".join(
                f'<sheet name="{name}" sheetId="{i}" r:id="rId{i}"/>' for i, name in enumerate(tabs, 1)) + "</sheets></workbook>")
            z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                       + "".join(f'<Relationship Id="rId{i}" Target="{files[name]}"/>' for i, name in enumerate(tabs, 1))
                       + "</Relationships>")
    return buffer.getvalue()


NORTH = "PLAY,DN,DIST,COV\n" + "".join(f"{i},1,10,3\n" for i in range(1, 6))
EAST = "PLAY,DN,DIST,COV\n" + "".join(f"{i},3,8,1\n" for i in range(1, 9)) + "9,2,5,Whip\n"


def test_every_tab_with_a_chart_is_read_as_its_own_game():
    got = FM.read_bytes("central.xlsx", _tabs({"North": NORTH, "Summary": "Cover 3,55%", "East": EAST, "Sheet4": ""}))
    assert [(g, n) for g, n in FM.games(FM.add(_book([]), got)[0])] == [("central - North", 5), ("central - East", 9)]
    assert got.text() == "14 snaps read." and got.unknown == {"Whip": 1} and got.ignored == ["PLAY"]
    assert got.notes == ["From 2 tabs: North (5) and East (9).", "No chart to read on Summary.",
                         "Counted, but not a coverage the planner knows: Whip (1)."]


def test_one_chart_in_a_workbook_keeps_the_name_of_the_file():
    got = FM.read_bytes("central.xlsx", _tabs({"Notes": "Bring the wind sock", "North": NORTH, "Sheet3": ""}))
    assert {s.game for s in got.snaps} == {"central"} and len(got.snaps) == 5
    assert got.notes == ["No chart to read on Notes."]
    assert FM.read_bytes("central.xlsx", _tabs({"North": NORTH, "Sheet2": ""})).notes == []


def test_a_tab_that_repeats_another_is_not_counted_twice():
    """A full chart and a copy of it filtered to third downs."""
    third = "PLAY,DN,DIST,COV\n" + "".join(EAST.splitlines(keepends=True)[1:9])
    for tabs in ({"All": EAST, "3rd downs": third}, {"3rd downs": third, "All": EAST}, {"All": EAST, "Copy": EAST}):
        got = FM.read_bytes("central.xlsx", _tabs(tabs))
        other = next(t for t in tabs if t != "All")
        assert len(got.snaps) == 9 and {s.game for s in got.snaps} == {"central"}, tabs
        assert f"{other} left out: its rows are all on All." in got.notes


def test_a_workbook_read_again_replaces_its_own_tabs():
    book, _ = FM.add(_book([]), read(NORTH, game="week 1"))
    first = FM.read_bytes("central.xlsx", _tabs({"North": NORTH, "East": EAST}))
    book, n = FM.add(FM.add(book, first)[0], first)
    assert n == 14 and [g for g, _ in FM.games(book)] == ["week 1", "central - North", "central - East"]
    assert len(book.game_plan.film) == 19


def test_tabs_nobody_named_are_numbered():
    got = FM.read_bytes("central.xlsx", _tabs({"North": NORTH, "East": EAST}, named=False))
    assert sorted({s.game for s in got.snaps}) == ["central - Sheet 1", "central - Sheet 2"]


def test_a_note_about_one_tab_says_which():
    odk = "ODK,DN,DIST,COV\nD,1,10,3\nD,2,5,3\nO,1,10,1\n"
    notes = FM.read_bytes("c.xlsx", _tabs({"North": NORTH, "East": odk})).notes
    assert "East: 1 marked O left out: those are snaps against the other defense." in notes


def test_the_larger_share_is_the_pressure_to_plan_for():
    snaps = _film((3, 8, "Cover 0", True, 5), (3, 8, "Cover 0", False, 3), (3, 8, "Cover 3", False, 2))
    said = [t for t in _why(_book(snaps), THIRD, "Double Slant") if t.startswith("Quick game")]
    assert said == ["Quick game: they have played Cover 0 8 times in 10 on 3rd & 7+"]


def test_two_charted_coverages_are_too_few_to_plan_for():
    snaps = _film((3, 8, "Cover 0", None, 2), (3, 8, None, None, 6))
    assert not any("Cover 0" in t for p in _book().plays for t in _why(_book(snaps), THIRD, p.name))


# ── names that say less, or more, than a number ──────────────────────────────

@pytest.mark.parametrize("text, means", [
    ("4 under 3 deep", "Cover 3"), ("3 deep 4 under", "Cover 3"), ("3-Deep, 4-Under", "Cover 3"),
    ("5 under 2 deep", "Cover 2"), ("3 Under 3 Deep", "3 Under 3 Deep"), ("3 deep 3 under", "3 Under 3 Deep"),
    ("3 Fire Zone", "3 Under 3 Deep"), ("Cover 3 Fire Zone", "3 Under 3 Deep"),
    ("2 Deep Man", "Cover 2 Man"), ("2 deep man under", "Cover 2 Man"), ("2 Man Under", "Cover 2 Man"),
    ("1 Man Free", "Cover 1"), ("3 Sky", "Cover 3"), ("1 Robber", "Cover 1"), ("4 Palms", "Cover 4"), ("3 deep", "Cover 3"),
])
def test_a_coverage_is_named_for_how_many_are_deep(text, means):
    assert FM.coverage_name(text) == means


@pytest.mark.parametrize("text", ["1 High", "2 High", "2-High", "1 high shell", "2 Shell", "4 under", "Cover 1 High"])
def test_a_shell_is_not_a_coverage_so_somebody_is_asked(text):
    assert FM.coverage_name(text) not in FM.KNOWN
    assert read(f"DN,DIST,COV\n1,10,{text}\n").unknown == {FM.coverage_name(text): 1}


def test_yards_gained_are_not_yards_to_go():
    got = read("D&D,YARD LN,PLAY TYPE,YDS,COVERAGE\n2nd & Long,-40,Run,6,3\n3 & G,4,Pass,12,1\n")
    assert [(s.down, s.distance) for s in got.snaps] == [(2, None), (3, 4)] and "YDS" in got.ignored
    assert read("DN,YTG,COV\n1,10,3\n").snaps[0].distance == 10


def test_a_word_means_the_coverage_however_it_is_typed():
    chart = "DN,DIST,COV\n1,10,Bronco\n"
    for typed in ("cover 4", "C4", "Quarters", "Cover 4"):
        assert read(chart, words={"Bronco": typed}).snaps[0].coverage == "Cover 4", typed
        book = FM.translate(_book(read(chart).snaps), {"bronco": typed})
        assert book.game_plan.film[0].coverage == "Cover 4", typed
    for call in (lambda: read(chart, words={"Bronco": "Stallion"}), lambda: FM.translate(_book([]), {"Bronco": "Stallion"})):
        with pytest.raises(ValueError, match="No coverage called 'Stallion'"):
            call()


@pytest.mark.parametrize("heading, field", [
    ("Blitz (Y/N)", "blitz"), ("Dist (yds)", "distance"), ("Down & Dist", "dd"), ("Def Formation", "front"),
    ("Defense", None), ("(notes)", None)])
def test_headings_with_a_remark_on_them(heading, field):
    assert FM.column(heading) == field


def test_a_chart_that_replaces_a_different_one_says_so():
    book, _ = FM.add(_book([]), read(NORTH, game="export"))
    assert FM.replaces(book, read(NORTH, game="export")) is None          # the same film again
    assert FM.replaces(book, read(EAST, game="east")) is None
    assert FM.replaces(book, read(EAST, game="export")) == \
        "This took the place of the chart already called export (5 snaps). To keep both, give one another name."
