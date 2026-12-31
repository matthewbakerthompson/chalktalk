"""
chalktalk.pressure — who is coming, who blocks them, and where the ball goes.

For a pass with a defense on the field, count the rush against the protection,
name the man nobody gets to, and find a throw that is out before he arrives:

    from chalktalk import pressure
    from chalktalk.templates import coverages as C, defense as D

    smash = passing.smash().vs(D.NICKEL_425(), C.zero_blitz)
    print(pressure.check(smash).text())
    # 5 to block, 6 coming: N is free. Hot: X on the hitch.

`against(play)` runs the same check against three stock pressures, whatever
defense is on the play, and `gaps(book)` lists the passes with no answer.

How the free man is found
-------------------------
The blockers are the linemen and anybody else with a block. Each rusher is
matched with a blocker who can get to him, the down linemen first and then
from the inside out, so the man left over is the widest one off the line:

- a lineman can take a man outside him, or one coming up to two gaps back
  across the ball;
- in a slide he takes only the side he slides to, so a full slide leaves the
  edge behind it to a back;
- a back can take anyone.

In man coverage a defender whose man stays in to block can rush too, so
keeping a back in against an all-out blitz does not add a blocker.

This is the arithmetic of a protection, not a staff's own rules: a team that
declares a Mike or sorts its slide another way can leave a different man free.
"""
from __future__ import annotations

import math
from functools import lru_cache
from typing import Literal, Optional

from pydantic import BaseModel

from .models.assignment import Assignment
from .models.block import BlockKind
from .models.defense import DefensePlayer, DefensiveFormation, DefensiveRole
from .models.play import Play, Playbook, PlayType
from .models.player import Position
from .models.qb import QBAction
from .models.route import Route, RouteType
from .templates import blocking as B
from .templates import coverages as C
from .templates import defense as D
from .templates import routes as R

VERDICTS = ("picked_up", "exchange", "hot", "boot", "screen", "trouble")
Verdict = Literal["picked_up", "exchange", "hot", "boot", "screen", "trouble"]

#: How far back across the ball a lineman can go for a rusher, in yards: two gaps.
ACROSS = 5.0
#: A throw is hot when the route breaks within this many yards of the snap...
QUICK_BREAK = 6.0
#: ...and at least this far off straight upfield, in degrees.
BREAK_ANGLE = 30.0
#: Routes that are run through a quick break to somewhere deep.
_DEEP = {RouteType.CORNER, RouteType.POST, RouteType.WHEEL, RouteType.SEAM, RouteType.FLY,
         RouteType.COMEBACK, RouteType.DIG, RouteType.CURL, RouteType.IN}
#: Not routes at all: a fake or a block drawn as one.
_NOT_ROUTES = {RouteType.RUN, RouteType.BLOCK}
#: Routes that cross the formation first, so the last choice for a quick throw.
_CROSSERS = {RouteType.DRAG, RouteType.MESH}
_BACKS = {Position.RB, Position.FB}
_LINE_ORDER = [Position.RB, Position.FB, Position.TE, Position.Y, Position.H]


class Hot(BaseModel):
    """A receiver who is open for business before the free man gets home."""
    player: str
    route: str                      # "slant"; empty for a route drawn by hand

    def text(self) -> str:
        return f"{self.player} on the {self.route}" if self.route else self.player


class Fix(BaseModel):
    """One change to the play that gives it an answer. `apply` makes it."""
    kind: Literal["keep_in", "quick_route"]
    player: str
    text: str


class Check(BaseModel):
    """One play against one rush."""
    blockers: list[str]
    rushers: list[str]
    adds: list[str] = []            # man defenders who can rush because their man is blocking
    extra: list[str] = []           # rushers from off the line
    dropping: list[str] = []        # down linemen who drop into coverage instead
    free: list[str] = []            # rushers nobody gets to
    hot: list[Hot] = []             # the quick throws, best first
    fixes: list[Fix] = []
    verdict: Verdict = "picked_up"

    @property
    def answered(self) -> bool:
        """Whether the play has something to do about this rush."""
        return self.verdict != "trouble"

    def count(self) -> str:
        """"5 to block, 6 coming"."""
        text = f"{len(self.blockers)} to block, {len(self.rushers)} coming"
        if self.adds:
            text += f", and {_and(self.adds)} can add on"
        return text

    def text(self) -> str:
        """The check as a coach would say it, in one line."""
        throw = f" Hot: {self.hot[0].text()}." if self.hot else ""
        if self.verdict == "screen":
            return f"{len(self.rushers)} coming: a screen lets them come and throws behind them."
        if self.verdict == "boot":
            first = f" First throw: {self.hot[0].text()}." if self.hot else ""
            if not self.free:
                return f"The edge he boots to is clean.{first}"
            return f"Nobody blocks {_and(self.free)}: he is the quarterback's to beat.{first}"
        if self.verdict == "exchange":
            drops = f"{_and(self.dropping)}, who {'drops' if len(self.dropping) == 1 else 'drop'},"
            late = f" If it doesn't, hot to {self.hot[0].text()}." if self.hot else ""
            return (f"{self.count()}: enough if the line passes off {drops} "
                    f"for {_and(self.extra)}.{late}")
        if self.verdict == "picked_up":
            return f"{self.count()}: picked up."
        free = f"{_and(self.free)} {'is' if len(self.free) == 1 else 'are'} free"
        if self.verdict == "hot":
            return f"{self.count()}: {free}.{throw}"
        return (f"{self.count()}: {free}, and no route breaks quick enough to beat "
                f"{'him' if len(self.free) == 1 else 'them'}.")


def _and(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


# ── the rush ─────────────────────────────────────────────────────────────────

_PATHS = {DefensiveRole.RUSH: C.rush, DefensiveRole.CONTAIN: C.contain,
          DefensiveRole.BLITZ: C.blitz}


def _entry(d: DefensePlayer) -> float:
    """Where a rusher crosses the line of scrimmage, left to right.

    The designer saves a rush without its path, which is a formula, so it is
    worked out again from the role when it is missing.
    """
    a = d.assignment
    path = list(a.path) if a is not None else []
    if len(path) < 2:
        role = a.role if a is not None else DefensiveRole.RUSH
        path = _PATHS.get(role, C.rush)(d).path
    points = [(d.x + p.x, d.y + p.y) for p in path]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if y1 <= 0 < y0:
            return x0 + (x1 - x0) * y0 / (y0 - y1)
    return points[-1][0]


def _comes(d: DefensePlayer) -> bool:
    """A defender sent after the quarterback, or a down lineman with nothing
    else to do: no job yet, or two gaps, which on a pass is a rush."""
    if d.assignment is None or d.assignment.role is DefensiveRole.TWO_GAP:
        return d.is_dl
    return d.assignment.is_pressure


def _rush(defense: DefensiveFormation) -> list[DefensePlayer]:
    """Who is coming."""
    return [d for d in defense.players if _comes(d)]


# ── the protection ───────────────────────────────────────────────────────────

def _blockers(play: Play) -> list[Assignment]:
    out = []
    for a in play.assignments:
        if a.player.is_ol:
            if a.route is None:
                out.append(a)
        elif a.is_blocking:
            out.append(a)
    return out


def _slides(a: Assignment) -> int:
    """+1 or -1 for a man who takes a gap to one side, 0 for one who has a man."""
    if a.block is None or a.block.kind not in (BlockKind.SLIDE, BlockKind.FAN):
        return 0
    dx = a.block.path[-1].x if a.block.path else 0.0
    return 1 if dx > 0 else -1 if dx < 0 else 0


def _can_take(a: Assignment, x: float, blockers: list[Assignment]) -> bool:
    """Whether this blocker can get to a man crossing the line at `x`."""
    if a.player.position in _BACKS:
        return True
    here, way = a.player.x, _slides(a)
    if way:
        last = not any((b.player.x - here) * way > 0 for b in blockers
                       if b is not a and b.player.position not in _BACKS)
        ahead = (x - here) * way
        return ahead >= -0.5 and (last or ahead <= ACROSS)
    if abs(here) < 0.5:                                    # the center goes either way
        return abs(x - here) <= ACROSS
    out = 1 if here > 0 else -1
    return (x - here) * out >= -ACROSS


def _free(blockers: list[Assignment], rush: list[tuple[DefensePlayer, float]]) -> list[str]:
    """
    The rushers nobody gets to. Each is given a blocker in turn, moving
    earlier blockers to other men when that makes room, so a man is left free
    only when no arrangement picks him up along with everyone before him.
    """
    has: dict[int, int] = {}                               # blocker -> rusher

    def place(r: int, tried: set[int]) -> bool:
        for b, blocker in enumerate(blockers):
            if b in tried or not _can_take(blocker, rush[r][1], blockers):
                continue
            tried.add(b)
            if b not in has or place(has[b], tried):
                has[b] = r
                return True
        return False

    return [rush[r][0].label for r in range(len(rush)) if not place(r, set())]


# ── the throw ────────────────────────────────────────────────────────────────

def _off_vertical(dx: float, dy: float) -> float:
    return math.degrees(math.atan2(abs(dx), dy))


def is_quick(route: Route) -> bool:
    """
    Whether a route is a throw against pressure: it breaks within six yards of
    the snap, and it isn't on its way somewhere deep.
    """
    if route.route_type in _DEEP or route.route_type in _NOT_ROUTES or len(route.waypoints) < 2:
        return False
    if route.route_type is RouteType.CUSTOM and route.waypoints[-1].y > 10:
        return False
    run = 0.0
    for a, b in zip(route.waypoints, route.waypoints[1:]):
        if run > QUICK_BREAK:
            return False
        if _off_vertical(b.x - a.x, b.y - a.y) >= BREAK_ANGLE:
            return True
        run += math.hypot(b.x - a.x, b.y - a.y)
    return False


def _hots(play: Play, blockers: list[Assignment], left: list[DefensePlayer]) -> list[Hot]:
    """
    The quick throws, best first: to the side the free man left, then in the
    order the quarterback reads them, with a crossing route last because it
    has to clear the line first.
    """
    blocking = {a.player.label for a in blockers}
    side = sum(d.x for d in left) / len(left) if left else 0.0
    coverage = play.defense.coverage if play.defense else None
    found = []
    for a in play.assignments:
        if a.route is None or a.player.label in blocking or a.qb is not None \
                or not is_quick(a.route):
            continue
        away = abs(side) >= 1.0 and a.player.x * side < 0
        read = play.read_order(a.player.label, coverage) or 9
        found.append(((a.route.route_type in _CROSSERS, away, read, abs(a.player.x - side)), a))
    found.sort(key=lambda f: f[0])
    return [Hot(player=a.player.label,
                route="" if a.route.route_type is RouteType.CUSTOM else a.route.route_type.value)
            for _, a in found]


# ── the check ────────────────────────────────────────────────────────────────

def check(play: Play) -> Optional[Check]:
    """
    The play against the defense on it. None for a run or an RPO, whose line
    is run blocking, and for a play with no defense.
    """
    found = _check(play)
    if found is not None and found.verdict == "trouble":
        found.fixes = _fixes(play, found)
    return found


def _check(play: Play) -> Optional[Check]:
    defense = play.defense
    if defense is None or play.play_type not in (PlayType.PASS, PlayType.SCREEN):
        return None
    rush = _rush(defense)
    blockers = _blockers(play)
    names = [a.player.label for a in blockers]
    out = Check(blockers=names, rushers=[d.label for d in rush],
                extra=[d.label for d in rush if not d.is_dl],
                dropping=[d.label for d in defense.dl
                          if d.assignment is not None and d.assignment.is_coverage])
    if play.play_type is PlayType.SCREEN:
        out.verdict = "screen"
        return out

    qb = play.qb
    if qb is not None and qb.action is QBAction.BOOT:
        return _boot(play, out, rush, blockers, 1 if qb.direction >= 0 else -1)

    adds = [d for d in defense.players
            if d.assignment is not None and d.assignment.role is DefensiveRole.MAN
            and d.assignment.covers in names]
    out.adds = [d.label for d in adds]
    order = sorted(((d, _entry(d)) for d in rush), key=lambda r: (not r[0].is_dl, abs(r[1])))
    order += [(d, d.x) for d in sorted(adds, key=lambda d: abs(d.x))]     # they come late
    out.free = _free(blockers, order)
    left = [d for d in defense.players if d.label in (out.free or out.extra)]
    out.hot = _hots(play, blockers, left)
    if out.free:
        out.verdict = "hot" if out.hot else "trouble"
    elif out.dropping and out.extra and len(blockers) <= len(order):
        out.verdict = "exchange"
    return out


def _boot(play: Play, out: Check, rush: list[DefensePlayer], blockers: list[Assignment],
          way: int) -> Check:
    """
    The line goes one way and the quarterback the other, so the edge he runs
    to is blocked only by a back or tight end sent there; he takes the first
    man. One left over is the quarterback's to beat. Two are not.
    """
    edge = max((abs(a.player.x) for a in blockers if a.player.is_ol), default=4.0)
    helped = sum(1 for a in blockers if not a.player.is_ol and a.block is not None
                 and a.block.path and a.block.path[-1].x * way > 0)
    out.free = [d.label for d in sorted(rush, key=lambda d: abs(_entry(d)))
                if _entry(d) * way >= edge][helped:]
    side = [d for d in rush if d.label in out.free]
    out.hot = _hots(play, blockers, side)
    out.verdict = "boot" if len(out.free) <= 1 else "hot" if out.hot else "trouble"
    return out


# ── what would answer it ─────────────────────────────────────────────────────

def apply(play: Play, fix: Fix) -> Play:
    """The play with one fix made."""
    if fix.kind == "keep_in":
        a = play.assignment(fix.player)
        side = 1 if a is not None and a.player.x >= 0 else -1
        return play.keep_in(fix.player, B.PASS_SET(side))
    return play.with_route(fix.player, R.SLANT())


def _fixes(play: Play, found: Check) -> list[Fix]:
    """
    The changes that give the play an answer, each tried before it is offered:
    a back or tight end kept in, and a quick route by the receiver nearest the
    man who is free.
    """
    out: list[Fix] = []
    running = [a for a in play.assignments if a.route is not None and not a.player.is_ol
               and a.player.label not in found.blockers and a.qb is None]
    boot = play.qb is not None and play.qb.action is QBAction.BOOT
    near = sorted((a for a in running if a.player.position in _LINE_ORDER and abs(a.player.x) <= 8),
                  key=lambda a: _LINE_ORDER.index(a.player.position))
    for a in [] if boot else near:
        fix = Fix(kind="keep_in", player=a.player.label,
                  text=f"Keep {a.player.label} in to block and it's picked up.")
        after = _check(apply(play, fix))
        if after is not None and not after.free:
            out.append(fix)
            break
    left = [d.x for d in play.defense.players if d.label in found.free] if play.defense else []
    side = sum(left) / len(left) if left else 0.0
    wide = sorted((a for a in running if a.player.position not in _BACKS),
                  key=lambda a: (abs(side) >= 1.0 and a.player.x * side < 0, abs(a.player.x - side)))
    if wide:
        out.append(Fix(kind="quick_route", player=wide[0].player.label,
                       text=f"A slant by {wide[0].player.label} gets the ball out in time."))
    return out


# ── the pressures a pass should have an answer to ────────────────────────────

#: What `against` checks: the five-man fire zone from each side, and all-out man.
STOCK = [("Fire Zone Rt", C.fire_zone, 1), ("Fire Zone Lt", C.fire_zone, -1),
         ("Zero", C.zero_blitz, 1)]

#: The coverages the coverage picker can show that are pressures (`DriveState.look`).
LOOKS = {"cover 0": "Zero", "3 under 3 deep": "Fire Zone"}


@lru_cache(maxsize=None)
def _nickel(name: Optional[str] = None) -> DefensiveFormation:
    """The stock nickel, or with a fire zone on it: zone drops don't depend on
    the offense, so they are worked out once. Man match-ups do."""
    base = D.NICKEL_425().clear_assignments()
    return next((call(base, None, side) for n, call, side in STOCK if n == name), base)


def against(play: Play, look: Optional[DefensiveFormation] = None,
            only: Optional[str] = None) -> list[tuple[str, Check]]:
    """
    The play against each stock pressure, from a nickel 4-2-5 unless another
    look is given; `only` keeps the ones whose name starts with it ("Fire
    Zone"). Empty for a run or an RPO.
    """
    out = []
    for name, call, strength in STOCK:
        if only and not name.startswith(only):
            continue
        if look is None and call is C.fire_zone:
            found = check(play.vs(_nickel(name)))
        else:
            base = look.clear_assignments() if look is not None else _nickel()
            found = check(play.vs(base, call, strength))
        if found is None:
            return []
        out.append((name, found))
    return out


def unanswered(play: Play, look: Optional[DefensiveFormation] = None,
               only: Optional[str] = None) -> list[str]:
    """The stock pressures that leave a man free with nothing quick to throw."""
    return [name for name, found in against(play, look, only) if not found.answered]


def gaps(book: Playbook, look: Optional[DefensiveFormation] = None
         ) -> list[tuple[Play, list[str]]]:
    """The passes in a book with no answer to one or more stock pressures."""
    return [(p, missing) for p in book.plays if (missing := unanswered(p, look))]


__all__ = ["Check", "Hot", "Fix", "check", "apply", "against", "unanswered", "gaps", "is_quick",
           "STOCK", "LOOKS", "VERDICTS"]
