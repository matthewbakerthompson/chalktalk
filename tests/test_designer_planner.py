"""
The planner, the difficulty score and the scout run in Python now (the designer
asks for them; tests/test_designer_views.py). What the page still does itself:
give plays their ids, order reads against a coverage, and stretch the code key.
These run that code in node against Python on the same books.
"""
import json
import os
import shutil
import subprocess
import tempfile

import pytest

from chalktalk import codes as K
from chalktalk.catalog import passing, running
from chalktalk.models import GamePlan, Playbook, Role
from chalktalk.models import situation as S
from chalktalk.models.situation import Hash

from chalktalk import designer

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node is not installed")


def tag(play, **kw):
    return play.model_copy(update=kw)


def _book(**plan) -> Playbook:
    plan = {"starters": ["power-right", "stick"], **plan}
    return Playbook(name="Wk 3", game_plan=GamePlan(**plan), plays=[
        tag(running.inside_zone(), series="Zone", role=Role.BASE,
            situation=S.Situation(label="Openers")),
        tag(passing.mesh_concept(), situation=S.Situation(label="Openers", hash_mark=Hash.LEFT)),
        tag(running.speed_sweep(), series="Zone", role=Role.CONSTRAINT,
            tell="Backside LB flowing hard"),
        tag(passing.y_cross(), series="Zone", role=Role.PLAY_ACTION),
        tag(running.power_right(), situation=S.Situation(down=3, distance=2)),
        tag(passing.four_verticals(), series="Zone", role=Role.SHOT, difficulty=3,
            situation=S.Situation(down=3, distance=9)),
        tag(passing.stick(), favorite=True, situation=S.Situation(down=3, distance=5, yard_line=15)),
        tag(passing.smash(), series="Zone", role=Role.TRICK),
        tag(passing.mesh_concept(), situation=S.Situation(label="Two Minute")),
    ]).with_ids()


def _js(book, body: str):
    html = designer.build()
    script = html[html.index("<script>") + len("<script>"):html.rindex("</script>")].rstrip()
    assert script.endswith("boot();")
    script = script[:-len("boot();")]
    prelude = ("globalThis.window = globalThis;\n"
               "globalThis.document = {getElementById: () => null, addEventListener() {},"
               " createElement: () => ({})};\n"
               "globalThis.localStorage = {getItem: () => null, setItem() {}, removeItem() {}};\n")
    data = book if isinstance(book, dict) else book.model_dump(mode="json")
    tail = (f"\n;const __book = ensureIds(normalizeBook({json.dumps(data)}));\n"
            f"Promise.resolve((function () {{ {body} }})())"
            ".then(got => process.stdout.write(JSON.stringify(got)));\n")
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "designer.js")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(prelude + script + tail)
        run = subprocess.run([NODE, path], capture_output=True, text=True, encoding="utf-8")
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout)


def test_ids_are_made_the_same_way():
    raw = Playbook(name="x", plays=[passing.mesh_concept(), passing.mesh_concept(),
                                    tag(passing.stick(), id="mesh-concept-2"), running.power_right()])
    # The model fills ids in; hand the browser the book as it was saved, without them.
    data = raw.model_dump(mode="json")
    for p, saved in zip(data["plays"], [None, None, "mesh-concept-2", None]):
        p["id"] = saved
    assert _js(data, "return __book.plays.map(p => p.id);") == [p.id for p in raw.plays]
    assert [p.id for p in raw.plays] == ["mesh-concept", "mesh-concept-3", "mesh-concept-2", "power-right"]


def test_reads_against_a_coverage_match_python():
    from chalktalk.models.qb import QBAction, QBPlan
    plan = QBPlan(action=QBAction.DROPBACK).progression("Z", "H", "RB").progression("H", "Z", vs="Cover 2")
    covs = [None, "Cover 2", "cover 2 ", "Cover 3", ""]
    js = _js(_book(), f"const plan = {plan.model_dump_json()};"
                      f" return {json.dumps(covs)}.map(c => readsAgainst(plan, c));")
    assert js == [plan.reads_against(c) for c in covs]


def test_sha256_hmac_and_key_stretching_match_python():
    import hashlib
    import hmac
    msgs = ["", "abc", "a" * 55, "a" * 56, "a" * 64, "a" * 200, "Wk 3 Central|1st half|wristband|0"]
    js = _js(_book(), f"return {json.dumps(msgs)}.map(m => [hex(sha256(utf8(m))), hex(hmacSha256(utf8('key'), utf8(m)))])"
                      ".concat([[hex(keyBytes('k7qm-2xra 9fpd-hw4c'))]]);")
    for (h, mac), m in zip(js, msgs):
        assert h == hashlib.sha256(m.encode()).hexdigest()
        assert mac == hmac.new(b"key", m.encode(), hashlib.sha256).hexdigest()
    assert js[-1][0] == K.key_bytes("K7QM2XRA9FPDHW4C").hex()


def test_the_play_sheet_shows_the_concept_python_names():
    """The page draws the line `views.play_view` sends; it has no concept table of its own."""
    from chalktalk.designer import views
    sent = [views.play_view(passing.smash()), views.play_view(running.inside_zone())]
    body = ("const els = {};"
            " document.getElementById = id => els[id]"
            " || (els[id] = {appendChild() {}, querySelector: () => null, hidden: false, textContent: ''});"
            " document.createElement = () => ({appendChild() {}});"
            " play = __book.plays[0];"
            f" const sent = {json.dumps(sent)}; const out = [];"
            " for (const view of sent){"
            "   ask = () => view; renderPlayView();"
            "   out.push([els.pConcept.hidden, els.pConcept.textContent]); }"
            " return out;")
    shown, hidden = _js(_book(), body)
    assert shown == [False, "Smash · vertical stretch on the corner · intermediate · built for Cover 2"]
    assert hidden == [True, ""]
    with open(designer._TEMPLATE, encoding="utf-8") as fh:
        assert "conceptOf" not in fh.read()


def test_the_play_sheet_draws_the_pressure_check_python_sends():
    """Who is free, each stock pressure, and a button for each change offered."""
    from chalktalk.catalog import playaction
    from chalktalk.designer import views
    from chalktalk.templates import coverages as CV, defense as DF
    shot = playaction.pa_shot().vs(DF.NICKEL_425(), CV.zero_blitz)
    odd = passing.smash().vs(DF.NICKEL_425(), CV.zero_blitz)
    odd = odd.model_copy(update={"defense": odd.defense.model_copy(update={"players": [
        d.model_copy(update={"label": "<i>N"}) if d.label == "N" else d for d in odd.defense.players]})})
    sent = [views.play_view(p) for p in (shot, odd, running.inside_zone())]
    body = ("const made = [], els = {};"
            " const node = () => ({kids: [], appendChild(k) { this.kids.push(k); }, querySelector: () => null});"
            " document.getElementById = id => els[id] || (els[id] = node());"
            " document.createElement = () => { const n = node(); made.push(n); return n; };"
            " play = __book.plays[0];"
            f" const sent = {json.dumps(sent)}; const out = [];"
            " for (const view of sent){"
            "   made.length = 0; ask = () => view; renderPlayView();"
            "   out.push({hidden: els.pRush.hidden, html: els.pRush.innerHTML || '', free: freeMen,"
            "             fixes: made.filter(n => n.onclick).map(n => n.innerHTML)}); }"
            " return out;")
    stuck, hot, run = _js(_book(), body)
    assert not stuck["hidden"] and "M is free" in stuck["html"] and 'class="note bad"' in stuck["html"]
    assert stuck["free"] == ["M"] and stuck["fixes"] == ["A slant by Y gets the ball out in time."]
    assert "Has an answer to every stock pressure." in hot["html"] and hot["fixes"] == []
    assert "&lt;i&gt;N is free" in hot["html"] and "<i>N" not in hot["html"]
    assert run["hidden"] and run["free"] == []


def _saved(game_plan, link=None):
    """What Save writes for a book of one play, and whether the page calls it unsaved."""
    one = Playbook(name="Wk 3", plays=[passing.smash()]).with_ids().model_dump(mode="json")
    one["game_plan"] = game_plan
    if link == "blank":
        one["plays"] = []
    return _js(one, "book = __book; bookIndex = 0; play = book.plays[0];"
                    f" fileLink = {json.dumps(link if isinstance(link, dict) else None)};"
                    " if (fileLink) fileSaved = playJson();"
                    " return [fileContent(), fileUnsaved()];")


FILM = [{"down": 3, "distance": 8, "coverage": "Cover 1", "game": "central"}]


def test_a_plan_is_not_lost_when_a_book_of_one_play_is_saved():
    for plan in ({"film": FILM}, {"opponent": "Central"}, {"log": [{"play": "smash"}]},
                 {"calls": {"methods": ["boards"]}}):
        file, unsaved = _saved(plan, {"name": "smash.json", "path": "smash.json", "kind": "play"})
        assert file["kind"] == "book" and unsaved, plan
    file, _ = _saved({"film": FILM})
    back = Playbook.model_validate_json(file["text"])
    assert [s.coverage for s in back.game_plan.film] == ["Cover 1"] and len(back.plays) == 1


def test_film_on_a_blank_book_counts_as_unsaved():
    file, unsaved = _saved({"film": FILM}, "blank")
    assert file["kind"] == "book" and unsaved
    assert _saved(None, "blank")[1] is False


def test_one_play_with_an_empty_plan_still_saves_as_a_play():
    from chalktalk.models import GamePlan
    link = {"name": "smash.json", "path": "smash.json", "kind": "play"}
    for plan in (None, {}, {"log": [], "calls": {}}, {"film": [], "opponent": None, "name": "Game plan"},
                 GamePlan().model_dump(mode="json")):
        file, unsaved = _saved(plan, link)
        assert file["kind"] == "play" and not unsaved, plan


_SLOW = ("const nap = ms => new Promise(r => setTimeout(r, ms)), els = {};"
         " document.getElementById = id => els[id] || (els[id] = {innerHTML: '', textContent: ''});"
         " book = __book; bookIndex = 0; play = book.plays[0];"
         " renderAll = pushUndo = planEdited = toast = () => {};")


def test_two_charts_added_at_once_are_both_kept():
    """Each request carries the film from before it, so they have to take turns."""
    kept = _js(_book(), _SLOW + "return (async () => {"
               " globalThis.FileReader = class { readAsDataURL(f){ setTimeout(() => { this.result = 'x,eA=='; this.onload(); }, 1); } };"
               " api = async (name, asked) => { const body = JSON.parse(JSON.stringify(asked));"      # as it is sent
               "   await nap(body.name === 'a.csv' ? 30 : 5);"
               "   if (body.name === 'bad.csv') throw new Error('no');"
               "   return {film: [...((body.book.game_plan || {}).film || []), {game: body.name}], text: '', detail: ''}; };"
               " await Promise.all([addFilm([{name: 'a.csv'}]), addFilm([{name: 'bad.csv'}]), addFilm([{name: 'b.csv'}])]);"
               " return book.game_plan.film.map(s => s.game); })();")
    assert kept == ["a.csv", "b.csv"]


def test_film_goes_to_the_book_it_was_added_to():
    film = _js(_book(), _SLOW + "return (async () => {"
               " globalThis.FileReader = class { readAsDataURL(f){ setTimeout(() => { this.result = 'x,eA=='; this.onload(); }, 1); } };"
               " api = async () => { await nap(15); return {film: [{game: 'a'}], text: '', detail: ''}; };"
               " const adding = addFilm([{name: 'a.csv'}]); await nap(5);"
               " book = Object.assign({}, book, {game_plan: null}); await adding;"
               " return book.game_plan; })();")
    assert film is None


def test_a_coverage_never_lands_on_a_look_picked_after_it():
    """The last thing the coach picked is what stays, whichever answer comes back first."""
    out = _js(_book(), _SLOW + "return (async () => {"
              " api = async (name, body) => { await nap(body.name === 'cover_1' ? 20 : 5);"
              "   return {defense: {players: [], coverage: body.name}}; };"
              " const look = {players: [], coverage: 'front', _key: 'A'}, other = {players: [], coverage: 'other', _key: 'B'};"
              " play.defense = look; let asked = applyCoverage('cover_1'); play.defense = other; await asked;"
              " const kept = play.defense.coverage;"
              " play.defense = look; asked = [applyCoverage('cover_1'), applyCoverage('cover_3')]; await Promise.all(asked);"
              " const last = play.defense.coverage, key = play.defense._key;"
              " play.defense = look; await applyCoverage('cover_3'); await applyCoverage('cover_1');"
              " return [kept, last, key, play.defense.coverage]; })();")
    assert out == ["other", "cover_3", "A", "cover_1"]


def test_the_game_panel_offers_coverages_not_front_descriptions():
    from chalktalk.templates import coverages as CV, defense as DF
    front = passing.smash().model_copy(update={"defense": DF.GOAL_LINE_64()})
    assert "/" in front.defense.coverage
    own = passing.smash().vs(DF.NICKEL_425(), CV.cover_3)
    own = own.model_copy(update={"defense": own.defense.model_copy(update={"coverage": "Bronco"})})
    for play, has in ((front, False), (own, True)):
        names = _js(Playbook(name="b", plays=[play]), "book = __book; play = book.plays[0]; return looksToCall();")
        assert (play.defense.coverage in names) is has and "Cover 3" in names


def test_one_change_to_the_film_that_fails_does_not_stop_the_next():
    said = _js(_book(), _SLOW + "return (async () => {"
               " inFilmTurn(() => { throw new Error('a drawing error'); }).catch(() => {});"
               " return inFilmTurn(() => 'ran'); })();")
    assert said == "ran"
