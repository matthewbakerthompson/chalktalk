"""
The designer's panels draw what Python works out (chalktalk/designer/views.py).
Each view has to say exactly what `planner`, `difficulty` and `scout` say when
a Python user calls them on the same book.
"""
import base64
import json

import pytest

from chalktalk import difficulty as D
from chalktalk import planner as P
from chalktalk import film, pressure, scout
from chalktalk.catalog import passing, playaction, running
from chalktalk.designer import server, views
from chalktalk.models import (DefensiveFormation, DriveScript, DriveState, FilmSnap, GamePlan, Outcome, Play, Playbook,
                              Role, Snap)
from chalktalk.models import situation as S
from chalktalk.templates import coverages as CV, defense as DF


def tag(play, **kw):
    return play.model_copy(update=kw)


def _book(**plan) -> Playbook:
    plan = {"starters": ["power-right", "stick"], **plan}
    book = Playbook(name="Wk 3", game_plan=GamePlan(**plan), plays=[
        tag(running.inside_zone(), series="Zone", role=Role.BASE, situation=S.Situation(label="Openers")),
        tag(passing.mesh_concept(), situation=S.Situation(label="Openers")),
        tag(running.speed_sweep(), series="Zone", role=Role.CONSTRAINT, tell="Backside LB flowing hard"),
        tag(passing.y_cross(), series="Zone", role=Role.PLAY_ACTION),
        tag(running.power_right(), situation=S.Situation(down=3, distance=2)),
        tag(passing.four_verticals(), series="Zone", role=Role.SHOT, difficulty=3,
            situation=S.Situation(down=3, distance=9)),
        tag(passing.stick(), favorite=True, situation=S.Situation(down=3, distance=5, yard_line=15)),
        tag(passing.smash(), series="Zone", role=Role.TRICK),
    ]).with_ids()
    script = P.fill_script(book, DriveScript(name="Opening drive"))
    return book.model_copy(update={"game_plan": book.game_plan.model_copy(update={"drives": [script]})})


def _logged(book: Playbook, results) -> Playbook:
    state, log = DriveState(), []
    for pid, outcome, gain in results:
        p = next(q for q in book.plays if q.id == pid)
        log.append(Snap(before=state, play=pid, call=p.call, outcome=outcome, gain=gain))
        state = P.advance(state, outcome, gain)
    return book.model_copy(update={"game_plan": book.game_plan.model_copy(update={"log": log})}), state


# ── the plan builder ──────────────────────────────────────────────────────────

def test_the_plan_view_says_what_the_planner_says():
    book = _book()
    view = views.plan_view(book, script=0)
    assert view["openers"] == P.openers(book) and view["starters"] == P.starters(book)
    assert view["check"] == P.check(book)
    numbers = P.numbers(book)
    assert [numbers[pid] for pid in view["order"]] == sorted(numbers.values())
    assert [(s["section"]["title"], s["ids"]) for s in view["sections"]] == \
           [(s.title, ids) for s, ids in P.sections(book)]
    assert [s["base"] for s in view["sections"]].count(True) == 1
    assert view["thresholds"] == list(P.plan_of(book).thresholds)
    for p in book.plays:
        d = D.difficulty(p)
        assert view["difficulty"][p.id] == {"score": d.score, "tier": d.tier,
                                            "tier_name": D.TIER_NAMES[d.tier], "reasons": d.reasons}


def test_the_script_tree_ranks_each_slot_the_way_it_will_be_called():
    book = _book()
    script = P.plan_of(book).drives[0]
    tree = views.plan_view(book, script=0)["tree"]
    assert [s["path"] for s in tree] == views.SCRIPT_PATHS
    for slot in tree:
        path = slot["path"]
        state = P.script_state(script, path)
        node = P.script_node(script, path)
        assert slot["pick"] == (node.play if node else None)
        if slot["reset"]:
            assert slot["ranked"] == [] and slot["label"] == "A first down"
            continue
        assert slot["label"] == state.label()
        expected = P.suggest(book, state, P.script_log(book, script, path), k=len(book.plays),
                             branches=False)
        assert [(r["play"], r["points"]) for r in slot["ranked"]] == [(s.play, s.points) for s in expected]


def test_the_drive_so_far_above_a_slot_is_the_calls_the_script_makes():
    book = _book()
    script = P.plan_of(book).drives[0]
    assert P.script_log(book, script, []) == []
    log = P.script_log(book, script, ["on", "off"])
    assert [s.play for s in log] == [script.first.play, script.first.on.play]
    assert log[1].before == P.script_state(script, ["on"])


def test_no_script_chosen_means_no_tree():
    view = views.plan_view(_book(), script=None)
    assert view["tree"] is None and view["scripts"][0]["name"] == "Opening drive"
    assert views.plan_view(_book(), script=7)["tree"] is None


# ── the Game panel ────────────────────────────────────────────────────────────

def test_the_game_view_ranks_the_way_suggest_does():
    book, state = _logged(_book(), [("inside-zone", Outcome.GAIN, 3)])
    view = views.game_view(book, state)
    picks = P.suggest(book, state, list(P.plan_of(book).log), k=3)
    assert view["suggestions"] == [s.model_dump(mode="json") for s in picks]
    assert view["label"] == state.label() == "2nd & 7, Own 28"
    assert view["check"] == P.check(book)


def test_the_log_reads_like_a_sideline_chart():
    book, state = _logged(_book(), [
        ("inside-zone", Outcome.GAIN, 6), ("mesh-concept", Outcome.INCOMPLETE, 0),
        ("stick", Outcome.SACK, 7), ("power-right", Outcome.PENALTY_THEM, 5)])
    view = views.game_view(book, state)
    t = P.plan_of(book).thresholds
    log = P.plan_of(book).log
    assert [r["ok"] for r in view["log"]] == [P.is_success(s.before, s.outcome, s.gain, t) for s in log]
    assert [r["what"] for r in view["log"]] == ["+6", "incomplete", "sack -7", "flag on them +5"]
    assert [r["name"] for r in view["log"]] == ["Inside Zone", "Mesh Concept", "Stick", "Power Right"]
    assert view["log"][0]["sit"] == "1&10 -25"
    counted = [r for r in view["log"] if r["ok"] is not None]
    assert view["summary"] == f"{sum(r['ok'] for r in counted)} of {len(counted)} on schedule"
    assert view["warning"] == P.alternation_warning(book, list(log))


def test_the_half_so_far_matches_the_scout():
    book, state = _logged(_book(), [("inside-zone", Outcome.GAIN, 6), ("speed-sweep", Outcome.GAIN, 13)])
    r = scout.report(book)
    half = views.game_view(book, state)["scout"]
    assert (half["snaps"], half["on"], half["notes"]) == (r.snaps, r.on, r.notes)
    assert [(s["label"], s["calls"]) for s in half["by_down"]] == [(s.label, s.calls) for s in r.by_down]


def test_the_script_is_followed_from_the_log():
    book = _book()
    script = P.plan_of(book).drives[0]
    view = views.game_view(book, DriveState(), script=0)
    assert view["scripted"]["play"] == script.first.play
    assert view["scripted"]["words"] == "the first call" and view["scripted"]["name"] == "Opening drive"
    book, state = _logged(book, [(script.first.play, Outcome.GAIN, 1)])      # off schedule
    path, node = P.follow(book, script, state, list(P.plan_of(book).log))
    view = views.game_view(book, state, script=0)
    assert view["scripted"]["path"] == path == ["off"]
    assert view["scripted"]["play"] == (node.play if node else None)
    assert view["scripted"]["words"] == "off schedule"


def test_a_finished_drive_offers_nothing():
    over = P.advance(DriveState(yard_line=5), Outcome.GAIN, 5)
    view = views.game_view(_book(), over, script=0)
    assert view["over"] and view["label"] == "Touchdown"
    assert view["suggestions"] == [] and view["scripted"] is None


# ── actions and the play sheet ────────────────────────────────────────────────

def test_advancing_is_the_planners_arithmetic():
    state = DriveState(down=2, distance=6, yard_line=60)
    got = views.advance(state, "gain", 4)["state"]
    assert DriveState.model_validate(got) == P.advance(state, Outcome.GAIN, 4)
    with pytest.raises(ValueError):
        views.advance(state, "fumble-ish", 0)


def test_drafting_and_filling_come_back_as_data_the_page_keeps():
    bare = Playbook(name="Bare", plays=[running.inside_zone(), running.speed_sweep(), passing.mesh_concept()])
    got = views.draft(bare)
    assert got["notes"] and Playbook.model_validate(got["book"]) == P.draft(bare).book
    book = _book()
    empty = DriveScript(name="Two minute", start=DriveState(yard_line=70))
    filled = DriveScript.model_validate(views.fill_script(book, empty)["script"])
    assert filled == P.fill_script(book, empty)


def test_the_play_sheet_shows_the_score_before_the_coachs_tier():
    p = tag(passing.four_verticals(), difficulty=1)
    auto = views.play_view(p)["auto"]
    d = D.difficulty(p.model_copy(update={"difficulty": None}))
    assert (auto["score"], auto["tier"], auto["reasons"]) == (d.score, d.tier, d.reasons)


def test_the_play_sheet_says_what_a_pass_attacks():
    assert views.play_view(passing.smash())["concept"] == \
        "Smash · vertical stretch on the corner · intermediate · built for Cover 2"
    # A coach's copy is still the concept its tags say.
    assert views.play_view(passing.smash().rename("Ohio"))["concept"].startswith("Smash · ")
    # A pass with no concept in its tags says how to give it one; a run says nothing.
    untagged = tag(passing.smash(), tags=["pass"])
    assert views.play_view(untagged)["concept"].startswith("No pass concept in its tags.")
    assert views.play_view(running.inside_zone())["concept"] is None


# ── a coverage on the field ───────────────────────────────────────────────────

@pytest.mark.parametrize("name", sorted({**CV.COVERAGES, **CV.FRONTS}))
def test_a_coverage_picked_on_the_page_is_pythons_call_against_this_play(name):
    call = {**CV.COVERAGES, **CV.FRONTS}[name]

    def jobs(defense):
        return [(d.label, d.x, d.y, d.assignment and d.assignment.model_copy(update={"path": []}))
                for d in defense.players]

    for play in (playaction.pa_shot(), passing.smash(), passing.mesh_concept(), running.inside_zone()):
        for look in (DF.NICKEL_425(), DF.THREE_FOUR_ODD(), DF.DIME_326()):
            got = DefensiveFormation.model_validate(views.coverage(play.vs(look), name)["defense"])
            want = play.vs(look, call).defense
            assert jobs(got) == jobs(want)
            assert (got.coverage, got.pressure) == (want.coverage, want.pressure)


def test_an_all_out_blitz_on_the_page_leaves_the_corners_in_man():
    got = views.coverage(playaction.pa_shot().vs(DF.NICKEL_425()), "zero_blitz")["defense"]
    covers = {d["label"]: d["assignment"]["covers"] for d in got["players"]}
    assert (covers["LCB"], covers["RCB"], covers["SS"]) == ("X", "Z", "Y")


def test_a_coverage_needs_a_defense_and_a_name():
    with pytest.raises(ValueError, match="Pick a defensive look first"):
        views.coverage(passing.smash(), "cover_3")
    with pytest.raises(ValueError, match="No coverage called"):
        views.coverage(passing.smash().vs(DF.NICKEL_425()), "cover_9")


# ── pressure on the play sheet ────────────────────────────────────────────────

def _against(play, call, *args):
    return play.vs(DF.NICKEL_425(), call, *args)


def test_the_play_sheet_says_who_is_free():
    zero = _against(passing.smash(), CV.zero_blitz)
    got = views.play_view(zero)["pressure"]
    found = pressure.check(zero)
    assert got["now"] == {"text": found.text(), "bad": False, "free": found.free}
    assert found.free == ["N"]
    assert [(s["name"], s["text"]) for s in got["stock"]] == \
        [(name, c.text()) for name, c in pressure.against(passing.smash())]
    assert got["summary"] == "Has an answer to every stock pressure."


def test_a_pass_with_no_answer_offers_changes_that_give_it_one():
    shot = playaction.pa_shot()
    got = views.play_view(shot)["pressure"]
    assert got["now"] is None                       # no defense on the field
    assert got["summary"] == "No answer to Zero."
    assert [s["bad"] for s in got["stock"]] == [False, False, True]
    assert got["fixes"] and got["fixes"][0]["text"] == "A slant by Y gets the ball out in time."
    fixed = Play.model_validate(views.pressure_fix(shot, got["fixes"][0])["play"])
    after = views.play_view(fixed)["pressure"]
    assert after["summary"] == "Has an answer to every stock pressure." and after["fixes"] == []
    # What is on the field comes first.
    on_field = views.play_view(_against(shot, CV.zero_blitz))["pressure"]
    assert on_field["now"]["bad"] and on_field["fixes"]


def test_a_run_says_nothing_about_pressure():
    assert views.play_view(running.inside_zone())["pressure"] is None
    assert views.play_view(_against(running.inside_zone(), CV.zero_blitz))["pressure"] is None


# ── the opponent's film ──────────────────────────────────────────────────────

CHART = "PLAY,DN,DIST,COVERAGE,BLITZ\n" + "1,3,8,1,Sam Fire\n" * 5 + "2,1,10,Bronco,\n" * 4 + "3,4,1,3,\n"


def _filmed():
    got = views.film_add(_book(), "central.csv", CHART.encode())
    book = _book()
    plan = P.plan_of(book).model_copy(update={"film": [FilmSnap.model_validate(s) for s in got["film"]]})
    return book.model_copy(update={"game_plan": plan}), got


def test_a_chart_comes_back_as_snaps_the_page_keeps():
    book, got = _filmed()
    assert got["text"] == "central: 10 snaps read."
    # What it means by Bronco is asked for in the builder, not said here.
    assert len(got["film"]) == 10 and got["detail"] == "Not used: PLAY."
    # A second game is added to the first; the plan it came from is untouched.
    more = views.film_add(book, "east.csv", CHART.encode())
    assert len(more["film"]) == 20 and len(book.game_plan.film) == 10
    with pytest.raises(ValueError, match="No column for the down"):
        views.film_add(book, "x.csv", b"a,b\n1,2\n")


def test_the_plan_view_reports_the_film():
    book, _ = _filmed()
    seen, r = views.plan_view(book)["film"], film.report(book)
    assert (seen["snaps"], seen["games"], seen["notes"]) == (10, [["central", 10]], r.notes)
    assert seen["unknown"] == [["Bronco", 4]] and "Cover 3" in seen["known"]
    row = next(x for x in seen["rows"] if x["label"] == "3rd & 7+")
    assert (row["snaps"], row["few"], row["coverage"], row["pressure"], row["named"]) == \
        (5, False, ["Cover 1 100%"], "5 of 5", "Sam Fire (5)")
    assert next(x for x in seen["rows"] if x["label"] == "4th & short")["few"] is True
    empty = views.plan_view(_book())["film"]
    assert (empty["snaps"], empty["rows"], empty["games"]) == (0, [], [])


def test_a_staffs_word_for_a_coverage_can_be_named_afterwards():
    book, _ = _filmed()
    named = [FilmSnap.model_validate(s) for s in views.film_name(book, "Bronco", "Cover 4")["film"]]
    assert [s.coverage for s in named].count("Cover 4") == 4
    assert not any(s.coverage == "Bronco" for s in named)


def test_the_game_panel_says_what_to_expect_until_a_look_is_picked():
    book, _ = _filmed()
    third = DriveState(down=3, distance=8)
    assert views.game_view(book, third)["film"] == film.expect(book, third).text()
    assert views.game_view(book, third.model_copy(update={"look": "Cover 3"}))["film"] is None
    assert views.game_view(_book(), third)["film"] is None


# ── through the server ────────────────────────────────────────────────────────

def test_the_server_answers_for_each_panel_and_reads_a_book_once(tmp_path):
    session = server.Session(str(tmp_path))
    book = json.loads(_book().model_dump_json())
    state = DriveState().model_dump(mode="json")
    plan = server.ROUTES["plan_view"](session, {"book": book, "script": 0})
    game = server.ROUTES["game_view"](session, {"book": book, "state": state, "script": 0})
    assert plan["tree"] and game["scripted"]["play"]
    assert server._book({"book": book}) is server._book({"book": json.loads(json.dumps(book))})
    assert server.ROUTES["advance"](session, {"state": state, "outcome": "gain", "gain": 12})["state"]["down"] == 1
    assert server.ROUTES["play_view"](session, {"play": book["plays"][0]})["auto"]["tier_name"]
    data = base64.b64encode(CHART.encode()).decode()
    filmed = server.ROUTES["film_add"](session, {"book": book, "name": "central.csv", "data": data})["film"]
    assert len(filmed) == 10
    book["game_plan"]["film"] = filmed
    assert len(server.ROUTES["film_name"](session, {"book": book, "name": "Bronco", "means": "Cover 4"})["film"]) == 10
    with pytest.raises(ValueError):
        server.ROUTES["film_add"](session, {"book": book, "name": "central.csv", "data": "not base64!"})
    seen = json.loads(passing.smash().vs(DF.NICKEL_425()).model_dump_json())
    assert server.ROUTES["coverage"](session, {"play": seen, "name": "cover_3"})["defense"]["coverage"] == "Cover 3"
    shot = json.loads(playaction.pa_shot().model_dump_json())
    fix = server.ROUTES["play_view"](session, {"play": shot})["pressure"]["fixes"][0]
    assert server.ROUTES["pressure_fix"](session, {"play": shot, "fix": fix})["play"]["assignments"]
    # a flag in the script index can't pick a script
    assert server.ROUTES["plan_view"](session, {"book": book, "script": True})["tree"] is None


def test_adding_a_chart_over_another_of_the_same_name_says_so():
    book, first = Playbook(name="b", plays=[passing.smash()]), "DN,DIST,COV\n1,10,3\n2,5,3\n"
    got = views.film_add(book, "export.csv", first.encode())
    book.game_plan = GamePlan(film=got["film"])
    assert "took the place" not in views.film_add(book, "export.csv", first.encode())["detail"]
    other = views.film_add(book, "export.csv", b"DN,DIST,COV\n3,8,1\n")
    assert len(other["film"]) == 1
    assert "This took the place of the chart already called export (2 snaps)." in other["detail"]
