"""
Pressure checks: who is rushing, who is left to block them, who comes free, and
where the ball goes before he gets there.
"""
import pytest

from chalktalk import adjustments as A
from chalktalk import pressure as PR
from chalktalk.catalog import all_plays, passing, playaction, running, screens
from chalktalk.models import Playbook
from chalktalk.models.play import PlayType
from chalktalk.templates import blocking as B
from chalktalk.templates import coverages as C
from chalktalk.templates import defense as D
from chalktalk.templates import routes as R
from chalktalk.templates import schemes as S

PLAYS = all_plays()
PASSES = sorted(k for k, p in PLAYS.items() if p.play_type is PlayType.PASS)


def versus(play, coverage, strength=1, look=D.NICKEL_425):
    return PR.check(play.vs(look(), coverage, strength))


def all_deep(play):
    """The same protection with nothing thrown quick: everybody runs a go."""
    for a in play.assignments:
        if a.route is not None:
            play = play.with_route(a.player.label, R.FLY())
    return play


# ── counting ─────────────────────────────────────────────────────────────────

def test_four_rushers_against_five_blockers_are_picked_up():
    c = versus(passing.smash(), C.cover_3)
    assert (len(c.blockers), len(c.rushers), c.free) == (5, 4, [])
    assert c.verdict == "picked_up"
    assert c.text() == "5 to block, 4 coming: picked up."


def test_one_more_than_they_can_block_leaves_a_man_free():
    c = versus(passing.smash(), C.zero_blitz)
    assert (len(c.blockers), len(c.rushers)) == (5, 6)
    assert len(c.free) == 1
    # The line takes the men in front of it first; the free man came from off it.
    assert c.free[0] not in {"LDE", "LDT", "RDT", "RDE"}


def test_the_line_takes_the_down_linemen_before_a_blitzer_inside_them():
    """In a 46 the linebackers blitz inside the ends. The ends are still the
    tackles' men, so a linebacker comes free, not an end."""
    c = versus(passing.smash(), C.zero_blitz, look=D.FORTY_SIX)
    assert c.free == ["W"]


def test_a_look_with_no_call_on_it_rushes_its_down_linemen():
    bare = passing.smash().vs(D.NICKEL_425())
    assert not bare.defense.has_assignments
    assert PR.check(bare).rushers == ["LDE", "LDT", "RDT", "RDE"]


def test_nothing_to_check_without_a_defense_or_without_a_pass():
    assert PR.check(passing.smash()) is None
    assert PR.check(running.inside_zone().vs(D.NICKEL_425(), C.zero_blitz)) is None
    assert PR.check(PLAYS["zone_stick"].vs(D.NICKEL_425(), C.zero_blitz)) is None


def test_a_defense_saved_by_the_designer_checks_the_same():
    """The page strips rush paths, which are formulas; the check must not need them."""
    play = passing.smash().vs(D.NICKEL_425(), C.zero_blitz)
    bare = play.model_copy(update={"defense": play.defense.model_copy(update={"players": [
        p.model_copy(update={"assignment": p.assignment and p.assignment.model_copy(update={"path": []})})
        for p in play.defense.players]})})
    assert PR.check(bare) == PR.check(play)
    # Every rusher crosses the line where his drawn path does.
    for call in (C.zero_blitz, C.fire_zone):
        for d in call(D.THREE_FOUR_BASE(), play.formation).rushers:
            stripped = d.model_copy(update={"assignment": d.assignment.model_copy(update={"path": []})})
            assert PR._entry(stripped) == pytest.approx(PR._entry(d)) != d.x or d.x == 0


# ── who can get to whom ──────────────────────────────────────────────────────

def test_an_overload_beats_an_even_count():
    """Five on five, but all five come from right of the center: the left
    tackle has nobody he can get to, so somebody is free."""
    look = D.NICKEL_425()
    xs = {"LDE": 1.0, "LDT": 2.5, "RDT": 4.0, "RDE": 6.0, "SS": 8.0}
    look = look.model_copy(update={"players": [
        p.model_copy(update={"x": xs.get(p.label, p.x), "y": 1.0 if p.label in xs else p.y})
        for p in look.players]})
    look = look.with_assignments({k: C.rush(look.player(k)) for k in xs})
    c = PR.check(passing.smash().vs(look))
    assert (len(c.blockers), len(c.rushers)) == (5, 5)
    assert c.free == ["SS"]


def test_a_full_slide_leaves_the_edge_behind_it_to_the_back():
    slid = passing.smash().with_scheme(S.slide(1), "Slide Rt")
    assert versus(slid, C.cover_3).free == ["LDE"]
    kept = slid.with_block("RB", B.PASS_SET(-1))
    assert versus(kept, C.cover_3).free == []
    # Sliding the other way leaves the other edge, and a flipped play agrees.
    assert versus(passing.smash().with_scheme(S.slide(-1)), C.cover_3).free == ["RDE"]
    assert PR.check(slid.vs(D.NICKEL_425(), C.cover_3).mirror()).free == ["LDE"]


def test_a_fire_zone_is_five_on_five_with_one_to_pass_off():
    """The numbers are even, and the line still has to hand one man to another:
    the end it was blocking drops and a defender it wasn't comes."""
    c = versus(passing.smash(), C.fire_zone, 1)
    assert (len(c.blockers), len(c.rushers), c.free) == (5, 5, [])
    assert c.verdict == "exchange"
    assert c.dropping == ["RDE"] and set(c.extra) == {"M", "SS"}
    assert c.text().startswith("5 to block, 5 coming: enough if the line passes off RDE, who drops, "
                               "for M and SS.")


def test_a_sixth_blocker_settles_a_fire_zone():
    assert versus(passing.dagger(), C.fire_zone, 1).text() == "6 to block, 5 coming: picked up."


def test_in_man_the_back_who_stays_in_can_bring_his_defender():
    """Against all-out man, keeping a back in is not one more blocker: the
    defender who had him is free to rush."""
    dagger = passing.dagger()                      # the back is in protection
    c = versus(dagger, C.zero_blitz)
    assert len(c.blockers) == 6 and len(c.rushers) == 6
    assert len(c.adds) == 1
    assert len(c.free) == 1


# ── the hot throw ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("route, quick", [
    (R.SLANT(), True), (R.QUICK_SLANT(), True), (R.HITCH(), True), (R.FLAT(), True),
    (R.ANGLE(), True), (R.SWING(), True), (R.DRAG(), True), (R.MESH(), True), (R.OUT(), True),
    (R.FLY(), False), (R.SEAM(), False), (R.POST(), False), (R.CORNER(), False), (R.DIG(), False),
    (R.CURL(), False), (R.COMEBACK(), False), (R.WHEEL(), False), (R.OUT(9, 11), False), (R.OUT(12, 14), False), (R.FADE(), False),
])
def test_which_routes_are_quick_enough_to_be_hot(route, quick):
    assert PR.is_quick(route) is quick


def test_the_hot_is_a_quick_route_from_where_the_free_man_left():
    c = versus(passing.smash(), C.zero_blitz)
    assert c.verdict == "hot"
    assert c.hot and all(h.player in {"X", "Y", "RB"} for h in c.hot)   # hitch, flat, angle
    free = D.NICKEL_425().player(c.free[0])
    first = passing.smash().assignment(c.hot[0].player).player
    assert (first.x > 0) == (free.x > 0)
    assert c.text() == (f"5 to block, 6 coming: {c.free[0]} is free. "
                        f"Hot: {c.hot[0].player} on the {c.hot[0].route}.")


def test_a_free_man_and_nothing_quick_is_trouble():
    c = versus(all_deep(passing.smash()), C.zero_blitz)
    assert c.verdict == "trouble" and c.hot == []
    assert c.text() == (f"5 to block, 6 coming: {c.free[0]} is free, and no route breaks "
                        "quick enough to beat him.")


def test_a_blocker_is_never_the_hot():
    for key in PASSES:
        for _, c in PR.against(PLAYS[key]):
            assert not {h.player for h in c.hot} & set(c.blockers), key


# ── what would fix it ────────────────────────────────────────────────────────

def test_keeping_the_back_in_is_offered_only_when_it_works():
    slid = all_deep(passing.smash()).with_scheme(S.slide(1))
    fixes = versus(slid, C.cover_3).fixes
    assert fixes[0].kind == "keep_in" and fixes[0].player == "RB"
    assert fixes[0].text == "Keep RB in to block and it's picked up."
    # Against all-out man his defender comes with him, so it would not help.
    zero = versus(all_deep(passing.smash()), C.zero_blitz)
    assert [f.kind for f in zero.fixes] == ["quick_route"]


def test_a_fix_does_what_it_says():
    for play, call in ((all_deep(passing.smash()).with_scheme(S.slide(1)), C.cover_3),
                       (all_deep(passing.smash()), C.zero_blitz)):
        loaded = play.vs(D.NICKEL_425(), call)
        for fix in PR.check(loaded).fixes:
            fixed = PR.apply(loaded, fix)
            assert fixed is not loaded and loaded == play.vs(D.NICKEL_425(), call)
            assert PR.check(fixed).verdict in ("picked_up", "exchange", "hot"), fix


def test_no_fix_is_offered_when_nothing_is_wrong():
    assert versus(passing.smash(), C.zero_blitz).fixes == []
    assert versus(passing.smash(), C.cover_3).fixes == []


# ── screens and boots ────────────────────────────────────────────────────────

def test_a_screen_wants_the_rush():
    c = PR.check(screens.rb_slip().vs(D.NICKEL_425(), C.zero_blitz))
    assert c.verdict == "screen" and c.answered
    assert c.text() == "6 coming: a screen lets them come and throws behind them."


def test_a_boot_leaves_an_edge_man_for_the_quarterback():
    naked = playaction.naked()
    c = PR.check(naked.vs(D.NICKEL_425(), C.cover_3))
    assert c.verdict == "boot"
    side = naked.qb.direction
    assert c.free == ["RDE" if side > 0 else "LDE"]
    assert c.text().startswith(f"Nobody blocks {c.free[0]}: he is the quarterback's to beat.")


def test_a_back_who_kicks_the_edge_out_has_the_first_man_there():
    """PA Boot sends the fullback at the end on the boot side."""
    boot = playaction.pa_boot()
    c = PR.check(boot.vs(D.NICKEL_425(), C.cover_3))
    assert (c.verdict, c.free) == ("boot", [])
    assert c.text() == "The edge he boots to is clean. First throw: Y on the drag."
    # Two come off that edge: he has the end, and the nickel is the quarterback's.
    c = PR.check(boot.vs(D.NICKEL_425(), C.zero_blitz))
    assert (c.verdict, c.free) == ("boot", ["N"])


# ── the pressures a play should have an answer to ────────────────────────────

def test_the_stock_pressures():
    names = [name for name, _ in PR.against(passing.smash())]
    assert names == ["Fire Zone Rt", "Fire Zone Lt", "Zero"]
    assert PR.against(running.inside_zone()) == []
    assert [name for name, _ in PR.against(passing.smash(), only="Fire Zone")] == names[:2]
    # The stock nickel is what an explicit one gives.
    for key in PASSES:
        assert PR.against(PLAYS[key]) == PR.against(PLAYS[key], D.NICKEL_425())


@pytest.mark.parametrize("key", PASSES)
def test_every_stock_pass_can_be_checked(key):
    for name, c in PR.against(PLAYS[key]):
        assert c.verdict in PR.VERDICTS, name
        assert c.text().endswith(".")
        assert c.answered == (c.verdict != "trouble")
        assert len(set(c.free)) == len(c.free) and set(c.free) <= set(c.rushers + c.adds)


def test_quick_game_always_has_an_answer():
    for key in ("stick", "double_slant", "spacing", "hitch_seam", "snag"):
        assert all(c.answered for _, c in PR.against(PLAYS[key])), key


def test_a_max_protected_shot_has_none_against_zero():
    assert PR.unanswered(PLAYS["pa_shot"]) == ["Zero"]
    book = Playbook(name="b", plays=[PLAYS["pa_shot"], PLAYS["stick"], PLAYS["inside_zone"]])
    assert [(p.name, missing) for p, missing in PR.gaps(book)] == [(PLAYS["pa_shot"].name, ["Zero"])]


def test_the_check_reads_the_same_flipped():
    """A mirrored play and defense give the mirrored answer, by count and verdict."""
    for key in PASSES:
        for call, strength in ((C.fire_zone, 1), (C.fire_zone, -1), (C.zero_blitz, 1), (C.cover_3, 1)):
            loaded = PLAYS[key].vs(D.NICKEL_425(), call, strength)
            here, there = PR.check(loaded), PR.check(loaded.mirror())
            assert (here.verdict, len(here.free)) == (there.verdict, len(there.free)), (key, call.__name__)


def test_an_adjustment_is_checked_too():
    """A.MAX keeps the back in: one more blocker against a four-man rush and a slide."""
    slid = passing.smash().with_scheme(S.slide(1)).vs(D.NICKEL_425(), C.cover_3)
    assert PR.check(slid).free == ["LDE"]
    assert PR.check(slid.adjust(A.MAX_PROTECT("RB"))).free == []


# ── the planner ──────────────────────────────────────────────────────────────

def _reasons(book, look, name):
    from chalktalk import planner as P
    from chalktalk.models import DriveState
    ranked = P.suggest(book, DriveState(look=look), [], k=len(book.plays), branches=False)
    return {r.text: r.points for s in ranked if s.name == name for r in s.reasons}


def _book(*keys):
    return Playbook(name="b", plays=[PLAYS[k] for k in keys])


def test_the_planner_lifts_the_plays_that_answer_a_pressure():
    book = _book("stick", "four_verticals", "pa_shot", "rb_slip", "inside_zone")
    look = "Cover 0"
    assert _reasons(book, look, "Stick")["Quick game against pressure: hot to Y on the hitch"] == 3
    assert _reasons(book, look, PLAYS["rb_slip"].name)["A screen against pressure"] == 3
    assert _reasons(book, look, "Four Verticals")["Has a throw against pressure: RB on the flat"] == 1
    shot = _reasons(book, look, PLAYS["pa_shot"].name)
    assert shot["Leaves a man free against Cover 0, with nothing quick to throw"] == -3
    # A run says nothing about it, and a coverage that isn't a pressure adds nothing.
    assert not any("pressure" in t for t in _reasons(book, look, PLAYS["inside_zone"].name))
    assert not any("pressure" in t for t in _reasons(book, "Cover 3", "Stick"))


def test_a_fire_zone_is_judged_from_its_worse_side():
    book = _book("dagger", "stick")
    assert _reasons(book, "3 Under 3 Deep", "Dagger")["Blocks up the pressure"] == 1
    # A slide with the back out leaves an edge whichever side they bring it from.
    slid = all_deep(PLAYS["smash"]).with_scheme(S.slide(1)).rename("Slid")
    got = _reasons(Playbook(name="b", plays=[slid]), "3 Under 3 Deep", "Slid")
    assert got["Leaves a man free against 3 Under 3 Deep, with nothing quick to throw"] == -3


def test_the_plan_check_names_the_passes_with_no_answer():
    from chalktalk import planner as P
    notes = P.check(_book("pa_shot", "pa_post_wheel", "stick"))
    assert (f"Nothing quick to throw when an all-out blitz leaves a man free: "
            f"{PLAYS['pa_shot'].name} and {PLAYS['pa_post_wheel'].name}.") in notes
    assert not any("Nothing quick" in n for n in P.check(_book("stick", "four_verticals")))
    # A long list names the first few.
    many = Playbook(name="b", plays=[PLAYS["pa_shot"].rename(f"Shot {i}") for i in range(1, 7)])
    assert any(n.endswith("Shot 1, Shot 2, Shot 3 and 3 more.") for n in P.check(many))


def test_the_count_says_who_can_add_on():
    text = versus(PLAYS["pa_shot"], C.zero_blitz).text()
    assert text.startswith("7 to block, 6 coming, and M and FS can add on: M is free")


@pytest.mark.parametrize("key", [k for k in PASSES if " Man" in (PLAYS[k].protection or "")])
def test_a_protection_named_for_its_blockers_has_that_many(key):
    import re
    named = int(re.search(r"(\d) Man", PLAYS[key].protection).group(1))
    assert len(PR.against(PLAYS[key])[0][1].blockers) == named, PLAYS[key].protection


# ── a look with only some of its jobs given ──────────────────────────────────

def _jobs(look, **jobs):
    """The look with a few defenders given a job, the way the designer's Role list does it."""
    from chalktalk.models.defense import DefensiveAssignment, DefensiveRole
    for label, job in jobs.items():
        look = look.assign(label, DefensiveAssignment(role=DefensiveRole(job)))
    return look


@pytest.mark.parametrize("jobs, coming, free", [
    ({"M": "blitz"}, 5, 0),
    ({"M": "blitz", "W": "blitz"}, 6, 1),
    ({"LCB": "zone"}, 4, 0),
    ({"M": "blitz", "LDT": "zone"}, 4, 0),              # a lineman who drops is the one who doesn't come
    ({"M": "blitz", "LDT": "two_gap", "RDT": "two_gap"}, 5, 0),
])
def test_linemen_with_no_job_or_two_gaps_still_rush(jobs, coming, free):
    found = PR.check(passing.smash().model_copy(update={"defense": _jobs(D.NICKEL_425(), **jobs)}))
    assert (len(found.rushers), len(found.free)) == (coming, free), found.text()


def test_two_gapping_tackles_count_under_a_coverage_too():
    look = _jobs(C.cover_3(D.NICKEL_425()), LDT="two_gap", RDT="two_gap", M="blitz", W="blitz")
    found = PR.check(passing.smash().model_copy(update={"defense": look}))
    assert len(found.rushers) == 6 and len(found.free) == 1


@pytest.mark.parametrize("name, call", list(C.COVERAGES.items()))
def test_a_full_call_already_says_who_rushes(name, call):
    from chalktalk import cli
    for front in cli.defense_registry().values():
        play = passing.smash().vs(front(), call)
        assert PR.check(play).rushers == [d.label for d in play.defense.rushers], (name, front)


def test_a_man_kept_in_is_out_of_the_reads():
    play = passing.four_verticals()
    qb = play.qb.progression("RB", "H", vs="Cover 2").progression("RB", vs="Cover 1")
    play = play.with_qb(qb)
    kept = PR.apply(play, PR.Fix(kind="keep_in", player="RB", text=""))
    assert play.qb.reads == ["H", "Y", "Z", "RB"] and kept.qb.reads == ["H", "Y", "Z"]
    assert kept.qb.reads_vs == {"Cover 2": ["H"]}        # with nobody left, he works the base order
    assert PR.apply(passing.smash(), PR.Fix(kind="quick_route", player="Y", text="")).qb.reads == passing.smash().qb.reads
