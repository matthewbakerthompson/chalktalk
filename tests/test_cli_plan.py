"""
The planner, the scout and every sheet, from the command line: the same
answers the designer shows, for a coach who'd rather type.
"""
import pytest

from chalktalk import cli, paper, planner
from chalktalk.catalog import passing, running, screens
from chalktalk.models import CallSystem, DriveState, Outcome, Playbook, Snap
from chalktalk.models import situation as S

KEY = "K7QM-2XRA-9FPD-HW4C"


def _book(methods=("wristband", "words"), log=False) -> Playbook:
    plays = [running.inside_zone(), running.power_right(), passing.mesh_concept(),
             passing.stick(), screens.rb_slip(), running.speed_sweep()]
    plays[2] = plays[2].at(S.Situation(down=3, distance=8))
    book = planner.draft(Playbook(name="Week 3", team="Owls", plays=plays)).book
    plan = book.game_plan.model_copy(update={"name": "Wk 3 vs Central",
                                              "calls": CallSystem(methods=list(methods))})
    if log:
        state, snaps = DriveState(), []
        for i, (outcome, gain) in enumerate([(Outcome.GAIN, 6), (Outcome.INCOMPLETE, 0), (Outcome.GAIN, 9)]):
            p = book.plays[i]
            snaps.append(Snap(before=state, play=p.id, call=p.call, outcome=outcome, gain=gain))
            state = planner.advance(state, outcome, gain)
        plan = plan.model_copy(update={"log": snaps})
    return book.model_copy(update={"game_plan": plan})


@pytest.fixture
def saved(tmp_path):
    def save(book, name="week3.json"):
        path = tmp_path / name
        book.save(str(path))
        return path
    return save


def _run(capsys, *argv) -> str:
    assert cli.main([str(a) for a in argv]) == 0
    out = capsys.readouterr().out
    assert out.isascii(), "terminal output stays ASCII"
    return out


def test_next_reads_like_the_game_panel(saved, capsys):
    book = _book()
    path = saved(book)
    out = _run(capsys, "next", path, "--down", 3, "--distance", 8, "--at", "opp 40")
    state = DriveState(down=3, distance=8, yard_line=40)
    picks = planner.suggest(book, state, k=3)
    lines = out.splitlines()
    assert lines[0] == state.label() == "3rd & 8, Opp 40"
    assert lines[1].startswith(f" 1. {picks[0].call}  ({picks[0].points:+d})")
    for r in picks[0].reasons:
        assert f"{r.points:+d}  {r.text}" in out


def test_next_can_leave_the_game_log_out(saved, capsys):
    book = _book(log=True)
    path = saved(book)
    fresh = _run(capsys, "next", path, "--fresh", "-k", 5)
    picks = planner.suggest(book, DriveState(), [], k=5)
    assert [line.split(". ", 1)[1].rsplit("  (", 1)[0] for line in fresh.splitlines()
            if line[:3].strip().rstrip(".").isdigit()] == [s.call for s in picks]


@pytest.mark.parametrize("spot,yards", [("own 25", 75), ("opp 32", 32), ("OWN 50", 50), ("8", 8), ("opp 1", 1)])
def test_the_spot_reads_like_a_coach_says_it(spot, yards):
    assert cli._spot(spot) == yards


@pytest.mark.parametrize("spot", ["midfield", "own 60", "0", "opp", "100"])
def test_a_spot_that_isnt_one_is_refused(spot):
    with pytest.raises(SystemExit, match="--at takes"):
        cli._spot(spot)


def test_scout_says_the_half(saved, capsys):
    path = saved(_book(log=True))
    out = _run(capsys, "scout", path)
    assert out.startswith("Wk 3 vs Central: 2 of 3 on schedule")
    assert "\nBy down\n  1st down   1 of 1 on schedule, 6 a call\n" in out
    assert "\nLeft on the sheet\n" in out
    empty = _run(capsys, "scout", saved(_book(), "empty.json"))
    assert "nothing logged yet" in empty


def test_scout_lists_what_breaks_each_tendency(saved, capsys):
    book = Playbook(name="Owls", plays=[running.inside_zone(), running.speed_sweep(),
                                        passing.mesh_concept()]).with_ids()
    runs = DriveState(hash_mark=S.Hash.RIGHT)
    throws = DriveState(down=2, distance=8, hash_mark=S.Hash.LEFT)
    log = [Snap(before=runs, play="inside-zone", call="IZ", gain=3) for _ in range(4)] \
        + [Snap(before=throws, play="mesh-concept", call="Mesh", gain=9) for _ in range(4)]
    book = book.model_copy(update={"game_plan": planner.plan_of(book).model_copy(update={"log": log})})
    out = _run(capsys, "scout", saved(book))
    assert "\nBreakers\n" in out
    # Nothing in this book throws from I-Form; the sweep is the run from Trips.
    assert "  From I-Form Pro Right, you have run 4 of 4\n" \
           "    Nothing in the book throws from I-Form Pro Right\n" in out
    assert "  From Shotgun Trips Right, you have thrown 4 of 4\n" \
           "    Shotgun Trips Right Speed Sweep\n" in out


def test_check_says_what_a_coordinator_would(saved, capsys):
    book = _book()
    out = _run(capsys, "check", saved(book))
    notes = planner.check(book)
    assert out.splitlines()[0] == (f"Week 3: {len(notes)} to look at" if notes else "Week 3: nothing to flag")
    for note in notes:
        assert f"  - {note}" in out


def test_draft_shows_its_work_and_saves_only_when_told(saved, capsys, tmp_path):
    bare = Playbook(name="Bare", plays=[running.inside_zone(), running.speed_sweep(), passing.mesh_concept()])
    path = saved(bare, "bare.json")
    out = _run(capsys, "draft", path)
    assert "not saved" in out and Playbook.load(str(path)).plays[0].series is None
    target = tmp_path / "drafted.json"
    out = _run(capsys, "draft", path, "-o", target)
    assert Playbook.load(str(target)).plays[0].series == planner.draft(bare).book.plays[0].series


def test_book_prints_any_sheet(saved, capsys, tmp_path):
    path = saved(_book())
    out = _run(capsys, "book", path, "--sheet", "callsheet", "--columns", 3)
    page = (tmp_path / "week3-callsheet.html").read_text(encoding="utf-8")
    assert "column-count:3" in page and out.startswith("Saved: ")
    target = tmp_path / "band.html"
    _run(capsys, "book", path, "--sheet", "wristband", "--size", "teen", "--copies", 2, "-o", target)
    assert "Teen 5 x 2.75 in" in target.read_text(encoding="utf-8")


def test_coded_sheets_take_the_key_and_never_print_it(saved, capsys, tmp_path, monkeypatch):
    path = saved(_book())
    with pytest.raises(SystemExit, match="Set a key first. Pass --key, or set CHALKTALK_KEY."):
        cli.main(["book", str(path), "--sheet", "qbcard"])
    _run(capsys, "book", path, "--sheet", "qbcard", "--key", KEY, "--size", "teen")
    page = (tmp_path / "week3-qbcard.html").read_text(encoding="utf-8")
    fingerprint = paper.info("qbcard", _book(), key=KEY)[0].split("fingerprint ")[1]
    assert f"Fingerprint {fingerprint}" in page and KEY not in page
    monkeypatch.setenv("CHALKTALK_KEY", KEY)
    out = _run(capsys, "book", path, "--sheet", "gameplan")
    assert f"fingerprint {fingerprint}" in out


def test_a_file_that_isnt_a_book_says_so(tmp_path):
    bad = tmp_path / "notes.json"
    bad.write_text('{"hello": 1}', encoding="utf-8")
    with pytest.raises(SystemExit, match="isn't a play or a playbook"):
        cli.main(["check", str(bad)])
    with pytest.raises(SystemExit, match="No such file"):
        cli.main(["scout", str(tmp_path / "missing.json")])


def test_pressure_says_who_is_free_and_where_the_ball_goes(saved, capsys):
    from chalktalk import pressure
    from chalktalk.catalog import playaction
    book = Playbook(name="Week 3", plays=[passing.smash(), playaction.pa_shot(), running.inside_zone()])
    out = _run(capsys, "pressure", saved(book))
    assert out.splitlines()[0] == "Week 3: 2 passes against Nickel 4-2-5"
    for play in book.plays[:2]:
        for name, found in pressure.against(play):
            assert f"{name:<13} {found.text()}" in out
    assert "Try: A slant by Y gets the ball out in time." in out
    assert out.splitlines()[-1] == f"No answer: {book.plays[1].name} (Zero)"
    assert "Inside Zone" not in out


def test_pressure_takes_a_stock_play_and_another_front(capsys):
    out = _run(capsys, "pressure", "stick", "-d", "dime_416")
    assert out.splitlines()[0] == "Stick against Dime 4-1-6"
    assert out.splitlines()[-1] == "Every pass has an answer."
    assert "no passes" in _run(capsys, "pressure", "inside_zone").lower()


def test_show_says_how_the_rush_is_handled(capsys):
    out = _run(capsys, "show", "smash", "-d", "nickel_425", "--coverage", "zero_blitz")
    assert "Rush: 5 to block, 6 coming: N is free. Hot: X on the hitch." in out
    assert "Rush:" not in _run(capsys, "show", "inside_zone", "-d", "NICKEL_BEAR")


CHART = ("ODK,DN,DIST,COVERAGE,BLITZ\n" + "D,3,8,1,Sam Fire\n" * 5 + "D,3,8,Bronco,\n"
         + "D,1,10,3,\n" * 6 + "K,4,3,,\n")


def test_film_reads_a_chart_by_itself(capsys, tmp_path):
    chart = tmp_path / "central.csv"
    chart.write_text(CHART, encoding="utf-8")
    out = _run(capsys, "film", chart)
    assert "central: 12 snaps read, 1 row left out" in out
    assert "Not used: " not in out
    assert "Counted, but not a coverage the planner knows: Bronco (1)." in out
    assert "They bring pressure on 3rd & 7+: 5 of 6, against 5 of 12 overall." in out
    assert "3rd & 7+         6  Cover 1 83%, Bronco 17%" in out


def test_film_goes_into_the_book_only_when_told(saved, capsys, tmp_path):
    chart = tmp_path / "central.csv"
    chart.write_text(CHART, encoding="utf-8")
    path = saved(_book())
    out = _run(capsys, "film", path, chart, "--word", "Bronco=Cover 4")
    assert "Not saved" in out and "Cover 4 17%" in out
    assert Playbook.load(str(path)).game_plan.film == []
    _run(capsys, "film", path, chart, "--game", "Week 1", "-o", path)
    book = Playbook.load(str(path))
    assert [s.game for s in book.game_plan.film] == ["Week 1"] * 12
    # With no chart it reads back what is there, and the planner uses it.
    assert "12 snaps from Week 1" in _run(capsys, "film", path)
    out = _run(capsys, "next", path, "--down", 3, "--distance", 8)
    assert "On 3rd & 7+ they have played Cover 1 on 5 of 6 and Bronco on 1, with pressure on 5." in out
    assert "they have played it 5 times in 6 on 3rd & 7+" in out
    assert _run(capsys, "film", path, "--remove", "Week 1", "-o", path)
    assert Playbook.load(str(path)).game_plan.film == []


def test_film_says_what_is_wrong(saved, tmp_path):
    bad = tmp_path / "notes.csv"
    bad.write_text("a,b\n1,2\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="notes.csv: No column for the down"):
        cli.main(["film", str(bad)])
    with pytest.raises(SystemExit, match="No such file"):
        cli.main(["film", str(tmp_path / "gone.csv")])
    with pytest.raises(SystemExit, match="No game called 'Week 9'"):
        cli.main(["film", str(saved(_book())), "--remove", "Week 9"])
    with pytest.raises(SystemExit, match="Bronco=Cover 4"):
        cli.main(["film", str(bad), "--word", "Bronco"])


def test_film_words_are_read_the_way_a_chart_is(tmp_path, capsys):
    chart = tmp_path / "central.csv"
    chart.write_text(CHART, encoding="utf-8")
    assert _run(capsys, "film", chart, "--word", "Bronco=cover 4") == _run(capsys, "film", chart, "--word", "Bronco=Cover 4")
    with pytest.raises(SystemExit, match="No coverage called 'Stallion'"):
        cli.main(["film", str(chart), "--word", "Bronco=Stallion"])


def test_film_says_when_one_chart_replaces_another(tmp_path, capsys):
    paths = []
    for folder, text in (("north", CHART), ("east", "DN,DIST,COV\n1,10,3\n")):
        (tmp_path / folder).mkdir()
        paths.append(tmp_path / folder / "export.csv")
        paths[-1].write_text(text, encoding="utf-8")
    assert "This took the place of the chart already called export" in _run(capsys, "film", *paths)
    assert "took the place" not in _run(capsys, "film", paths[0], paths[0])
