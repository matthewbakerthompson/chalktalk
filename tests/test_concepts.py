"""
The pass-concept table: every pass in the catalog is a concept, each concept
says what it attacks and what it is built to beat, and the plan check asks the
book for an answer to each coverage.
"""
import pytest

from chalktalk import planner as P
from chalktalk.catalog import all_plays
from chalktalk.concepts import CONCEPTS, concept_of
from chalktalk.models import Playbook, Role
from chalktalk.models import situation as S
from chalktalk.models.play import PlayType

PLAYS = all_plays()
PASSES = sorted(k for k, p in PLAYS.items() if p.play_type is PlayType.PASS)


@pytest.mark.parametrize("key", PASSES)
def test_every_pass_in_the_catalog_is_a_concept(key):
    c = concept_of(PLAYS[key])
    assert c is not None, f"{key}: add its concept to chalktalk/concepts.py"
    assert c.beats, f"{key}: say what {c.name} is built to beat"


def test_only_a_pass_is_a_concept():
    # RPO Stick carries the stick tag, but it is a run with a throw.
    assert "stick" in PLAYS["zone_stick"].tags and concept_of(PLAYS["zone_stick"]) is None
    assert concept_of(PLAYS["bubble_screen"]) is None
    assert concept_of(PLAYS["inside_zone"]) is None


def test_the_concepts_say_what_they_attack():
    assert (concept_of(PLAYS["smash"]).stretch, concept_of(PLAYS["smash"]).conflict) == (
        "vertical", "the corner")
    assert concept_of(PLAYS["stick"]).stretch == "triangle"
    assert concept_of(PLAYS["four_verticals"]).depth == "deep"
    # A copy renamed by the coach is still the concept its tags say.
    assert concept_of(PLAYS["mesh_concept"].rename("Ohio")).name == "Mesh"
    assert {c.stretch for c in CONCEPTS.values()} == {"horizontal", "vertical", "triangle", "man"}


def test_a_concept_says_itself_a_part_at_a_time():
    assert concept_of(PLAYS["smash"]).parts() == [
        "Smash", "vertical stretch on the corner", "intermediate", "built for Cover 2"]
    # A man beater has no zone defender to stretch.
    assert concept_of(PLAYS["mesh_concept"]).parts() == [
        "Mesh", "man beater", "intermediate", "built for man"]
    assert CONCEPTS["drive"].parts()[-1] == "built for Cover 4 or man"
    assert CONCEPTS["dagger"].parts()[-1] == "built for two-high shells or Cover 3"


def test_the_coverage_picker_now_knows_the_man_beaters():
    # Nothing in the catalog was tagged man-beater, so "Beats Cover 1" never came up.
    assert not any("man-beater" in p.tags for p in PLAYS.values())
    assert P.beats(PLAYS["mesh_concept"], "Cover 1")
    assert P.beats(PLAYS["four_verticals"], "cover 3")
    assert P.beats(PLAYS["smash"], "Tampa 2") and not P.beats(PLAYS["smash"], "Cover 3")
    # The play's own tags still count.
    assert P.beats(PLAYS["dagger"], "Cover 4")


def book(*keys) -> Playbook:
    return Playbook(name="x", plays=[PLAYS[k] for k in keys]).with_ids()


def test_the_check_asks_for_an_answer_to_each_coverage():
    notes = P.check(book("four_verticals", "flood", "inside_zone"))
    assert "Nothing in the book is written to beat Cover 1, Cover 2 or Cover 4." in notes
    notes = P.check(book("four_verticals", "mesh_concept", "smash", "mills", "stick"))
    assert not any("written to beat" in n for n in notes)
    # A book that doesn't throw isn't asked.
    assert not any("written to beat" in n for n in P.check(book("inside_zone", "power_right")))


def test_the_throwing_third_downs_are_asked_too():
    b = book("four_verticals", "mesh_concept", "smash", "mills", "stick")
    third = b.plays[0].model_copy(update={"situation": S.Situation(down=3, distance=9)})
    b = b.model_copy(update={"plays": [third] + b.plays[1:]})
    # Four Verticals is the only 3rd & 7+ call; the book answers everything else elsewhere.
    assert "3rd & 7+ has no answer to Cover 1, Cover 2 or Cover 4." in P.check(b)


def test_the_check_asks_for_something_against_pressure():
    notes = P.check(book("four_verticals", "flood", "dagger"))
    assert "Nothing in the book answers pressure: no quick game and no screen." in notes
    assert not any("pressure" in n for n in P.check(book("four_verticals", "stick")))
    assert not any("pressure" in n for n in P.check(book("four_verticals", "bubble_screen")))
