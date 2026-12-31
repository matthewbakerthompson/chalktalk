# Changelog

## Unreleased

**What will they bring, and what do we do about it?** A pass can be checked
against pressure: who comes free, and what beats him. A charted game of the
opponent's defense can be read into the game plan, and the planner, the plan
check and a new sheet use it. Coverages picked in the designer are now called
in Python against the play on the field, which fixes the all-out blitz.

### Pressure
- `chalktalk.pressure` counts blockers against rushers, names the free man,
  finds the quick throw and offers a change to a play with no answer: a back or
  tight end kept in, or a slant.
- It checks the defense on the field, or three stock pressures from a nickel
  front: a five-man fire zone from each side, and an all-out blitz.
- `chalk pressure` prints it for a playbook or a stock play. `chalk show`
  adds a **Rush** line when the play has a defense.
- In the designer, the play sheet has **Against pressure**, with a button for
  each change, and the free man is circled on the field.
- The planner scores it when Cover 0 or 3 Under 3 Deep is on the field, and
  the plan check names the passes with nothing quick to throw.

### Opponent film
- `chalktalk.film` reads a chart of the opponent's defense from `.csv` or
  `.xlsx`. It knows the usual column headings, and says which columns it
  ignored and which coverages it didn't know.
- A workbook with a tab per game is read as one game per tab. A tab that only
  repeats rows from another is left out.
- A blitz column can hold names, yes or no, how many blitzed or how many
  rushed.
- `chalk film` prints what they do by situation and adds charts to a playbook.
  In the designer, **Add a chart** is in step 1 of **Plan**; a chart can also
  be dropped on the page.
- When no coverage is entered, the planner plays to the film. The Game panel
  and `chalk next` show what to expect for the down and distance. Charted Cover
  0 and fire zones count as pressure, with or without a blitz column.
- The plan check lists the sections whose calls don't beat what the opponent
  plays there.
- New sheet: the opponent sheet (`--sheet opponent`), with your calls that beat
  what they play most in each situation.
- `GamePlan.film` holds the snaps (`FilmSnap`). Playbooks saved by earlier
  versions load unchanged. An earlier version opens a playbook that has film,
  but drops the film when it saves.

### Fixed
- In the designer, **Cover 0** and **Zero Blitz** sent every defender,
  corners included. They leave a man on each receiver, as in Python.
- A coverage picked in the designer is the same call Python makes for that
  play. The page had its own copy of the man match-ups.
- Calling a coverage over a pressure clears the pressure's name. Cover 1 after
  Cover 0 read "Cover 1 (All-out)".
- A book of one play with a game plan is saved as a playbook. It was saved as a
  single play, which dropped the plan and the game log.
- The Game panel's coverage list no longer offers front descriptions such as
  "Man / Cover 0" and "Cover 2 / Cover 3".
- PA Cross and PA Shot named their protection for one more blocker than they
  have. They are now "Max - 6 Man" and "Max - 7 Man", so their calls change.
  A copy already in a playbook keeps the name it was saved with.
- `A.MAX_PROTECT` names the protection for the number of blockers it makes.
  It always said "Max - 7 Man".
- `A.MAX_PROTECT` takes the back out of the quarterback's reads. In Python,
  `play.keep_in(label, block)` does the same for any receiver.
- `-d nickel_425` matches `NICKEL_425` instead of asking which defense was
  meant.
- `chalk show` prints ASCII, like the other commands.

## 0.14.0

**The planner plays against your own tendencies, and knows what each pass is
built to beat.** In the Game panel, a call that breaks a tendency the
self-scout has found comes up and a call the defense would expect goes down.
The halftime sheet lists what in the book breaks each tendency. Every pass in
the catalog is classified by the stretch it makes, the defender it puts in
conflict and the coverage it is built to beat, and the plan check uses that
to say which answers a book is missing.

### Tendency breakers
- The planner scores each call against the game log. A call is seen from its
  formation, its personnel, the down and distance, the hash, the field
  position, and any two of those, the way the self-scout counts the half.
- Among those looks, the strongest tendency is the one that counts: the
  larger share, then the more calls.
  - A call that breaks it gets **+2**: "Breaks a tendency: on 2nd & 7+, from
    the left hash, you have thrown 4 of 4".
  - A call that plays into it gets **-1**: "They'll expect it: in 21
    personnel, you have run 7 of 7".
- A play gets one such reason, from the strongest look, not two that cancel.
- Every look that leans counts, whether the halftime notes report it or not.
  After four runs from I-Form on 1st & 10 the notes say only "Overall", and a
  pass from Trips on 1st & 10 still breaks what the defense has seen on
  1st & 10.
- The half as a whole is never the reason. The reason names a look a defense
  can key on.
- The halftime sheet and `chalk scout` have a **Breakers** section. Under
  each tendency the notes report, it lists the calls in the book that break
  it: plays of the other kind, from the same formation or personnel when the
  tendency names one, placed in a call-sheet section that fits where the
  tendency last showed. When the book has none it says so: "Nothing in the
  book throws from I-Form Pro Right".
- In Python: `Report.leaning` holds every look that is a tendency,
  `Report.breakers` holds one `Breaker` per reported tendency (`plays`,
  `calls`, `missing`, and `answer()` for the line a sheet prints), and
  `scout.against(leaning, plan, state, play)` says which tendency a call
  meets and whether it breaks it.

### Pass concepts
- `chalktalk.concepts` classifies 30 concepts, covering every pass in the
  catalog, by:
  - **stretch**: horizontal, vertical (a high-low on one defender), triangle,
    or man (traffic and leverage);
  - **depth**: quick, intermediate or deep;
  - the **defender** in conflict;
  - the **coverage** it is built to beat: the answer coaching references give
    first, not every coverage it can find a hole in.
- `concept_of(play)` matches a play by its tags, so a renamed copy is still
  its concept. Only a pass is matched: RPO Stick is counted as a run.
- In the designer, the play sheet shows the concept under a pass's tags:
  "Smash · vertical stretch on the corner · intermediate · built for Cover
  2". A pass with no concept tag says how to give it one. Python works the
  line out (`views.play_view`); the page has no concept table of its own.
- A test fails when a pass is added to the catalog without a concept.

### The plan check
- `planner.check`, the Check step of **Plan** and `chalk check` ask a book
  that throws for an answer to Cover 3, Cover 1, Cover 2 and Cover 4:
  - in the whole book: "Nothing in the book is written to beat Cover 1,
    Cover 2 or Cover 4.";
  - in the 3rd & 4-6 and 3rd & 7+ sections, when they hold a pass: "3rd & 7+
    has no answer to Cover 1.";
  - and for pressure: "Nothing in the book answers pressure: no quick game
    and no screen."

### Changed
- One definition of a tendency: four calls from a look with eight in ten the
  same kind, the self-scout's. The planner's old rule, which lifted a play
  after three calls of one kind from one formation, is removed.

### Fixed
- **The coverage picker never lifted a play against Cover 1.** No stock play
  carried the `man-beater` tag, and Mesh, Four Verticals and Flood carried no
  coverage tag. `planner.beats` now reads a play's own tags and its
  concept's, so Mesh comes up against Cover 1 and Four Verticals against
  Cover 3.
- **A gain of part of a yard left a yard line that could not be saved.**
  `planner.advance(state, Outcome.GAIN, 3.5)` returned `yard_line=71.5` in a
  whole-number field, and a game log holding that state failed to load. The
  spot is now marked at the nearest whole yard line, a half going to the line
  ahead of the ball, and never on a goal line. First and goal is counted from
  the marked line.

### Installing
- CI tests Python 3.14 and 3.15 as well as 3.10 to 3.13.

### Documentation
- The README opens with a screenshot of the designer and three diagrams the
  library draws. `python examples/readme_images.py` redraws the diagrams into
  `docs/images/`. The images load on the PyPI page as well as on GitHub.

## 0.13.0

**The designer runs on your own machine and saves your files.**
`chalk design week3.json` starts a small server on 127.0.0.1, opens the
designer in your browser, and Save writes `week3.json`: the file a script
opens with `Playbook.load`. The hosted web app is gone; chalktalk is a Python
package with a designer of its own, not an app to keep online.

### The designer
- `chalk design FILE` edits that play or playbook, and Save writes it back. A
  file that doesn't exist yet is created on the first Save. With no file, Save
  asks for a name, relative to the folder `chalk design` was started in, and
  asks before replacing a file that is already there.
- Python checks every save loads back as a `Play` or `Playbook` before it
  writes, and writes it in one step, so a half-written file can't happen.
- Reload the page to pick up a change made to the file from Python. Unsaved
  work survives a reload as long as the file hasn't changed since; when it
  has, the file wins and the unsaved work is kept where the command palette
  can bring it back.
- It listens on this machine only, on port 8765 unless that is taken
  (`--port` picks another). The page carries a token that every request has
  to send back, and the server answers only to its own address, so no other
  site can drive it. Ctrl+C stops it.
- A click on open field lets go of a route instead of adding a point to it,
  and no longer throws away a lineman's block. Double-click to delete a handle
  works.
- A one-play file opened from the browser no longer shows unsaved changes the
  moment it opens.

### A folder for playbooks, and an icon to start the designer
- **Playbooks live in `Documents/chalktalk`** unless `--folder` or
  `CHALKTALK_FOLDER` names another (the real Documents folder on Windows,
  even when OneDrive has moved it). `chalk design` with no file starts there,
  and creates the folder the first time.
- **Open lists the playbooks in that folder**, newest first, with each one's
  title, play count and when it was saved, and the files opened recently on
  top. It opens the real file, so Save writes back to it instead of asking
  for a name. "From elsewhere…" still takes a file from the browser's picker.
- **Show in folder** opens the file manager on the playbook's file.
- When the designer has stopped, the page says so and how to get it back,
  instead of a save that fails with a network error. The work is kept in the
  browser either way.
- **`chalk shortcut`** puts a Chalktalk icon on the desktop and in the Start
  menu on Windows, an app in `~/Applications` on macOS, and an applications
  menu entry on Linux. It starts `chalk design --quiet` without a console
  window. `--folder` bakes a folder into it; `--remove` takes it away.
- **`chalk design --quiet`** stops by itself a minute or so after the last
  page is closed, or two minutes after starting if no page ever opens. A
  second launch with nothing to open brings the running designer to the
  front instead of starting another. Started without a console, it keeps
  what it would have printed in `designer.log` in chalktalk's data folder
  (`%APPDATA%\chalktalk` on Windows).
- The designer has an icon of its own in the browser tab.

### Installing, and finding help
- **Ready for `pip install chalktalk`.** The version is set in one place
  (`chalktalk.__version__`), the package metadata names the license
  (PolyForm Noncommercial 1.0.0) and the project's links, and the source
  package includes the changelog and the examples. CI builds the wheel and
  runs it from a clean install on Windows, macOS and Linux, and tests Python
  3.13 as well. Publishing a GitHub release uploads it to PyPI; RELEASING.md
  has the steps.
- **`chalk` on its own says what chalktalk is** and lists the commands by
  what they're for, instead of an argparse error. `chalk --help` shows the
  same. A mistyped command suggests the right one, and `chalk list` on its
  own lists what it can list.
- Help text and error messages name the command the way it was typed, so
  someone running `python -m chalktalk` gets examples that work as written.
- **Help in the designer:** `?` or F1, Help in the More menu, or the command
  palette. It covers getting started, the controls, where playbooks are kept
  (with a button that shows the folder), printing to PDF, and what to do
  when something goes wrong, and shows the version and a link to the
  documentation.
- The start screen says where Save keeps the playbook instead of mentioning
  Python, and `chalk shortcut` says where the new icon is.
- The README is plain documentation, with installation steps for coaches and
  a troubleshooting section.

### Printing, in Python
- **`chalktalk.paper` prints every sheet a staff uses from one playbook**:
  `paper.render(kind, book, ...)` for the playbook, call sheet, wristband,
  practice script, install book, drive cards, game plan, QB card, sign boards
  and halftime sheet, and `paper.info` says what a sheet will hold and what it
  is missing. The coded sheets take the staff's key and print its
  fingerprint, never the key.
- The drive cards, game plan, QB card, sign boards, halftime sheet and install
  book had no Python printer before; only the browser could print them. They
  are new in `renderer/plan_sheets.py` and `sheets.install_book_html`, and
  print the same pages the designer did.
- The designer's Print asks `chalk design` for the page, so every sheet comes
  from one place. The playbook and install book follow the layers on screen
  and the field level, as before. Write the call numbers into the plays asks
  Python for the call-sheet order.
- The browser's own copies of the sheets, and of the wristband codes, line
  calls and sign boards they printed, are gone, with the node tests that held
  them to Python. The page is about 640 lines shorter.

### The planner, difficulty and scout, in Python only
- The designer's Game panel, plan builder and play sheet ask `chalk design`
  for what they show (`designer/views.py`): the planner's picks with their
  reasons and branches, the scripted call, the log marked on and off
  schedule, the halftime numbers, the plan check, the drive-script tree
  ranked slot by slot, and every play's difficulty. Drafting the plan,
  filling a script and moving the chains after a result run there too.
- A panel keeps what it shows while a newer answer is on its way and redraws
  when it lands, so nothing jumps back after an edit. Answers take a few
  milliseconds; the server keeps the last few books it read, so asking again
  about the same book doesn't read it again, and it keeps the page's
  connection open between requests.
- `planner.script_log` gives the calls above a slot in a drive script as the
  drive so far, the way the slot is ranked.
- The browser's copies of the planner, the difficulty score, the scout and
  the down-and-distance arithmetic are gone, with the node tests that held
  them to Python: about 650 lines of the page.

### The same answers from the command line
- `chalk next week3.json --down 3 --distance 8 --at "opp 40" --look "Cover 3"`
  prints the planner's picks with their points, reasons and branches: the
  Game panel in a terminal. `--fresh` leaves the game log out.
- `chalk scout week3.json` prints the halftime report from the book's log:
  on schedule, third downs, what a scout sees, by down, what is working,
  explosives, what is set up and not called, and what is left on the sheet.
- `chalk check week3.json` prints what a coordinator would flag.
- `chalk draft week3.json` shows the blanks it would fill (series, roles, the
  call sheet, the openers) and saves only with `-o`.
- `chalk book week3.json --sheet KIND` prints any sheet in `chalktalk.paper`
  (`--columns`, `--size`, `--copies`, `--reps`, `--hashes`, `--per-row`). A
  coded sheet takes `--key` or `CHALKTALK_KEY`, and at a terminal asks for
  the key rather than leave it in shell history. Without `--sheet` it prints
  the playbook as before, and it now opens a single play's file as well.
- Everything printed to the terminal is plain ASCII.

### Removed
- `chalk site`, the installable web app (manifest, service worker, icons), the
  GitHub Pages workflow, and `docs/index.html` with the CI check that kept it
  in step. `chalk design --out` is gone too: the designer is served, not
  written out.
- `chalk demo` no longer writes `designer.html`; it prints the
  `chalk design` command that opens its playbook, and `--level` sets the
  playbook's hash marks.

## 0.12.0

**The half the way the other sideline breaks it down.** The self-scout now
counts run against pass by every look a defense sees before the snap, and it
says a tendency only once, from the broadest look that shows it.

### Self-scout
- Every snap is counted by:
  - formation;
  - personnel;
  - down and distance;
  - hash;
  - where the ball is;
  - and any two of those together.
- Down and distance, and the part of the field, use the plan's own sections,
  so a tendency names the part of the call sheet that breaks it: "2nd & 7+",
  "Red zone". A spot the plan has no section for gets the stock name:
  "1st & 4-6", "Coming out", "Midfield", "Fringe".
- **A look is said only when nothing broader says it already.** Four runs
  from I-Form and a power from I-Form Strong, when those are every 21
  personnel snap, make one note ("In 21 personnel, you have run 5 of 5"), not
  a second one for I-Form. When a formation is the whole of its personnel,
  the formation is the one said. A half that runs 20 of 24 says that once,
  and still says the one place it throws: "On 2nd & 7+, from the left hash,
  you have thrown 4 of 4: a scout sees it."
- Two looks together are said only when neither says it alone. Those are the
  tendencies a staff misses and a scout catches.
- The halftime sheet's **Your looks** table groups every look called four
  times or more under formation, personnel, down and distance, hash and
  field, with how many stayed on schedule.
- In Python, `Report.tendencies` carries every look by dimension (`by`), and
  `Report.leans` carries the ones the notes say.
- The designer's twin is held to Python on three halves, one of them with a
  staff's own sections.

### Changed
- The formation note has a comma now, like the rest: "From I-Form Pro Right,
  you have run 6 of 6: a scout sees it."
- When the whole half leans one way, it is said as "Overall, ..." in place of
  a formation note that said the same thing.

## 0.11.0

**What the half says about you.** The game log now reads back as a self-scout:
the numbers, the tendencies a scout would see, and what the staff has left.

### Self-scout
- `chalktalk.scout.report` counts the log back, with the plan's own thresholds:
  - snaps on schedule, overall and by down, with yards a call;
  - third downs converted;
  - explosive plays, 12 yards running and 16 throwing;
  - what is working, by yards a call;
  - your looks, run against pass.
- A tendency is four calls from one formation with eight in ten the same kind,
  and it is written the way a scout would put it: "From I-Form Pro Right you
  have run 6 of 6: a scout sees it."
- It also lists what is set up and not called (a series whose base has been
  shown), and what is left: the opening script, the drive starters, the
  favorites.
- The **Halftime** section in the Game panel shows it while the half is going
  on, and the **Halftime sheet** prints it in two columns.
- The designer carries a twin, held to Python by a test.

### The look on the field
- The Game panel has a **coverage** picker. Tell it what the defense is
  showing and the planner lifts the plays written to beat it (+3, from the
  `cover-2-beater`, `cover-3-beater`, `cover-4-beater`, `two-high-beater` and
  `man-beater` tags the catalog already carries), and the ones whose
  quarterback has his own order against that coverage (+1).
- Each snap remembers the look it was called against, so the self-scout counts
  the half by coverage: "vs Cover 3: 3 of 4 on schedule".

### Variations
- **Make variations** (the More menu, or the command palette) offers the alts
  a coach reaches for first, each as a thumbnail: the play flipped, the slot
  and the flanker in jet, orbit and across motion, and the same concept from
  other formations with the same personnel. Tick the ones you want and they
  land in the book as their own pages, built the way the Python adjustments
  build them.

### Fixed
- **Flip mirrored the players but not their jobs.** A play flipped in the
  designer kept every block path and the quarterback's footwork pointing the
  old way, so a flipped Power had its guard pulling away from the play. Flip
  now turns blocks (paths and targets) and the quarterback's plan over, the
  way `Play.mirror()` always has, and eight catalog plays hold the two
  together in a test.

## 0.10.0

**Twenty-four more plays.** The catalog goes from 54 concepts to 78, each one
function, tagged so the plan draft puts it in the right series and on the right
part of the call sheet.

### Catalog
- **Runs:**
  - Duo
  - Split Zone
  - Buck Sweep (both guards pull)
  - Pin Pull
  - Power Read
  - Speed Option, the first stock play with a pitch read
  - QB Counter
  - QB Draw
  - Toss Crack
- **Dropback:**
  - Shallow Cross
  - Dagger
  - China
  - Post Wheel
  - Hank
  - Double Post
  - Seam/Flat
  - Mills
- **Play action:** Post Wheel off power action.
- **Screens:** Swing and Double Screen.
- **RPOs:** Stick and Now, both off inside zone.
- **Scoring zone:**
  - Goal Line Leak (a dive fake with the tight end leaking behind the flow)
  - Fade/Out
- Difficulty across the catalog: 64 Basic and 14 Standard.

## 0.9.0

**Plan the week, call the game.** A step-by-step plan builder with scripted
drive patterns, a Game panel that follows them from each result, coded calls
whose format the key can vary, wristband inserts at their real size, reads by
coverage, favorites, and DIN lettering.

### Plan: the week
- The **Plan** button opens the game-plan builder in seven steps:
  - the game;
  - series and roles;
  - situations, as a grid of plays by call-sheet section;
  - the opening script and the drive starters;
  - drive scripts;
  - calling;
  - a check and the paper.
- **Draft the plan from this book** fills only what is blank, from what the
  plays already say about themselves, and lists every decision. It never
  overwrites the coach's own tags, sections or script, and it can be undone.
  In Python it is `planner.draft`.
- **Drive scripts** (`GamePlan.drives`, `DriveScript`, `ScriptCall`): drive
  patterns scripted in the week.
  - A script covers one set of downs: the 1st-down call, the 2nd-down call on
    and off schedule, then 3rd down under each.
  - Each slot shows where it will be called and lists the book in the
    planner's order for that spot, with points.
  - `fill_script` drafts the empty slots.
  - Scripts start from any of 13 spots, from backed up on the 3 to the goal
    line, plus two-minute, end of half and four-minute.
- **Favorites and drive starters.**
  - Star a play (★ beside its name) and the planner gives it +2 wherever it
    fits.
  - Drive starters (`GamePlan.starters`) are the go-to first calls of a drive.
    Once the opening script is done they get +4 on each drive's first snap.
- A staff's own call sheet puts a play added later in Base.

### Game: game day
- The drawer is now the **Game** panel (`D`). It follows a drive script from
  each result ("From Opening drive: off schedule"), with the planner's picks as
  the other options. `planner.follow` does the same in Python.
- Drive cards print the coach's scripts, then the planner's first calls from
  six common starts.

### Calling the plays
- **A format the key can vary.** Two teams on chalktalk know every format, so
  whatever a coach leaves to the key is drawn from the secret:
  - per game: codes as 47 or B7, and two or four symbols a board;
  - per period, never the same twice running: where a dummy digit hides in
    the signal, and which of two or three signals is live.
- **Line calls from the team's own words.**
  - The words come from a list (mix, animals, cities, things; 144 in all) or
    the team's own.
  - A coach can type each play's word, pick it from the list, or fill the
    blanks from the list.
  - The live signal is a colour, a number or the team's own word, or there is
    none and the key names which of two or three calls counts.
- **Wristbands print as inserts** at the real size of a wrist coach's window
  (youth 3.75 x 2.25 in, teen 5 x 2.75, adult 5.25 x 3.25), with dashed cut
  lines, capitals, and as many copies as players wear.
  - A numbered band fills its inserts in columns under situation headings.
  - A two-character coded band is a grid: first character down the side, last
    digit across the top, blank squares dead.
  - `wristband_html(band, size=..., copies=...)` matches in Python.

### Reads by coverage
- `QBPlan.reads_vs` keeps an order per coverage. `reads_against`,
  `read_order(label, coverage)` and `progression(..., vs=...)` read and set it.
- The designer numbers the reads for the coverage on the field, and so do the
  SVG and the PDF.
- In the play sheet the progression has a coverage picker. **Set reads** on a
  selected quarterback lets the coach tap receivers on the field in order.

### On a phone
- The Game panel is the part to use on a phone: it takes the whole screen and
  works one-handed.
- The plan builder works on a phone too. Its wide steps say they are easier on
  a tablet or a laptop, the script tree stacks in reading order, and printing
  points to a computer.

### Lettering
- The designer, the diagrams and the paper letter in DIN, the type of signs
  and scoreboards, in place of Inter. The fonts are ones each platform already
  has: Bahnschrift on Windows, DIN Alternate and DIN Condensed on Apple, and
  Roboto Condensed on Android. Nothing is embedded or fetched. Titles, the
  situation and the big numbers use the condensed cut.

### Fixed
- `Play.with_formation()`, and so `A.FORMATION`, carries every job across by
  player label: blocks, the quarterback's plan, motion and notes as well as
  routes and the ball carrier. It used to keep only routes, so Power from a new
  formation went from nine blocks and a handoff to nothing at all.
- Nothing is left pointing at a player who isn't there. Reads on players the
  new formation doesn't have are dropped, and so is a mesh with a missing back.
  The quarterback's footwork and mesh point stay as drawn.
- Paths go across unchanged. A route is still mirrored when its player lines up
  on the left; a block path never is.
- Motion starts from the player's new spot. It is kept if he lines up where he
  did, a preset (jet, orbit, ...) is run again from his new alignment, and
  anything else (a shift, a hand-placed start) is dropped rather than drawn from
  the old formation.
- The designer's formation picker follows the same rules and no longer drops
  the quarterback's plan. A node test holds it to the Python.

## 0.8.0

**The game plan.** Plays tagged with their jobs, a drive planner to rehearse
with during the week, three coded ways to get the call in, and a designer that
works on a phone.

### Game plan
- Plays carry a series, a role in it (base, complement, constraint,
  play-action, shot, trick, answer), the tell that calls for them, a line word
  and a difficulty override. `Playbook.game_plan` keeps the week's plan with
  the book: the level, what the team runs, the call-sheet sections, the
  opening script, how calls get in, and the drive log.
- Every play in a book has a stable id. Books saved before ids existed get them
  on load, in Python and in the designer, and in the same order.
- `chalktalk.planner` sorts the book into sections (down and distance, field
  zones, two- and four-minute) and checks the plan. It flags a constraint with no
  base play, a play above the team's level, no opening script, 3rd and short
  with no run, and too many board symbols to learn.

### Drive planner
- The Drive tab (`D`) rehearses a drive: set the situation, read the next three
  calls with every point explained, call one, tap what happened. Each call
  says what follows a gain and what follows no gain. The script comes first;
  a constraint waits until its base play has been shown; a tell the defense
  showed brings up its answer; a trick is used once; and a play that worked
  gets another look.
- The log marks each snap on or off schedule. The bar depends on the level:
  high school 40/50/100, college 50/70/100, NFL 45/60/100 (percent of the
  distance on 1st, 2nd, and 3rd and 4th down).
- Difficulty: an additive score from what a play asks of the players (motion,
  reads, progression, pullers, screen timing, tags, alerts, checks at the line),
  with tiers Basic 0-3, Standard 4-7 and Advanced 8+. The planner takes a point
  off for every point a play scores above what the team runs, and a tier the
  coach sets counts as repped.
- Print drive cards (the first calls from six common starts), the staff game
  plan, the QB card and sign boards.

### Calling the plays
- `chalktalk.codes`, twinned in the designer: everything comes from a key
  through HMAC-SHA256, so matching copies print on any machine with a shared
  fingerprint. The key is never saved in the book, the plan or a printout.
- Wristband numbers: fresh cards every half (or quarter, or game), extra codes
  for the top calls, dead codes, and no code keeps its play from one card to
  the next.
- Line calls: a code word per play for the game, a live colour that changes
  every half ("Blue... Tiger": only the live colour's call is real), dummy
  words, and burned words that become decoys.
- Sign boards: two or four symbols a board with one live cell that changes
  every half, decoys from the same symbols, and one rack for the whole game.
  Eight outlined shapes in five colours that stay distinct for colour-blind
  players. Prints the rack, the players' key and the signaler's sheet, with how
  far the boards read.

### On a phone
- The tools move to a tab bar, and each opens as a sheet from the bottom of
  the screen. The playbook, the play sheet and the drive planner take the
  screen, and arrows beside the name turn pages. Under the diagram are the
  description, the reads, each player's coaching point and the tags.
- Tap to draw, drag to move, double-tap to delete a handle, and pinch to zoom
  in on the line. On its side the phone gives the field the height. Hints say
  tap where a mouse would click.
- Exports and paper made on a phone are drawn at desk size.

### Fixed
- The game plan's title no longer names the opponent twice ("Wk 3 vs Central
  vs Central").
- Escape closes an open dialog in browsers that don't do it themselves.

## 0.7.0

**The designer goes to the sideline.** An installable web app that opens with
no connection, keeps every play on the coach's own device, and prints the paper
a game needs.

### Web app
- Published at https://matthewbakerthompson.github.io/chalktalk/ by a GitHub Pages workflow. Only
  the built site is public; the repository can stay private.
- `chalk site` (and `chalktalk.designer.site.build_site`) wraps the designer with
  a manifest, generated icons and a service worker for any static host. The
  designer file itself is unchanged and still self-contained.
- Installs from Chrome, Edge, Chromebooks and the iPad home screen, and opens
  offline. A new deploy replaces the cached version from the next launch.

### Your files
- Open and Save work with real files: `Ctrl+O`, `Ctrl+S`, `Ctrl+Shift+S`, a copy
  of one play, or a file dropped on the window. In Chrome, Edge and on
  Chromebooks, Save writes back to the same file, even after a restart. On an
  iPad, Save opens the share sheet; elsewhere it downloads.
- The playbook panel names the file the book belongs to and says whether it
  has unsaved changes; the Save button carries a dot until it's written.

### Paper
- Print (`Ctrl+P`): playbook, call sheet, wristband, practice script and install
  book, built in the browser with Python's stylesheet and call-sheet buckets. A
  test runs the browser's builders in node against `CallSheet`, `Wristband` and
  `Script`.
- The play sheet sets install day, call number and a call-sheet bucket, and the
  situation line names the section the play lands in. Call numbers can be
  written into the plays so every printed sheet agrees.

### Fixed
- Zone drops run to the edge of the zone they own, and each zone carries its
  defender's label, in the SVG, the PDF and the designer. Drops used to stop
  after six yards, which left deep zones floating with no visible owner.

### Licence
- The designer file carries the PolyForm Noncommercial notice, so every copy of
  it carries the terms.

## 0.6.0

**The designer, redrawn.** A canvas-first workspace, playbooks, one theme
table for every diagram, and a noncommercial licence.

### Designer
- Rebuilt as a canvas-first workspace: the field fills the window, a tool rail
  opens formation, line, defense, library and layer popovers (formations and
  looks picked from thumbnails), a dock holds a contextual inspector strip and a
  bench of player tokens, the play sheet is a drawer, and `Ctrl+K` opens a
  command palette over the whole catalog.
- Layers: hide routes, blocks, motion, the quarterback, reads, the defense, its
  assignments, zones or the title. Exports follow the toggles.
- Look toggle (turf / paper), arrow-key nudging, PNG export.
- Playbook mode. The designer holds a book — the same `Playbook` JSON Python
  reads — with a panel of live thumbnails: add, duplicate, delete with undo,
  drag to reorder, `[` and `]` to turn pages. Library concepts fill a blank page
  or join the book. Save writes the book once it has more than one play; Export
  offers the play, the book, and a client-side Print playbook in the paper look.
- Opening a different book stashes the previous working copy; the command
  palette restores it.
- Live route preview: with a player selected, a faint line runs from the end of
  his route to the cursor, labelled with the depth of the next point.
- A start screen on the first open: four featured concepts, the library, a
  file, or a blank formation. `Show the start screen` in the palette brings it back.
- Open a play or playbook file from the start screen, the Import dialog, the
  palette, or by dropping it on the window.
- A quieter bench: the five linemen are one group captioned with their scheme
  ("pass set", "hinge · wrap · down"), and the defense folds into one chip
  naming the look and the call. Opening it is remembered.

### Diagrams
- One theme table (`chalktalk/renderer/theme.py`) drives the SVG renderer, the
  PDF exporter and the designer. Two themes: `turf` for the screen, `paper` for
  print.
- New ink: chalk circles with a ring on the ball, dark squares for the defense,
  soft zone areas, a solid line of scrimmage, real sidelines with out of bounds,
  a name plate in the corner.
- Once a play has a yard line the five-yard grid is the real one, the tens are
  numbered and the end zone is drawn.
- `render(theme=..., hide=[...])`, `chalk render --theme --hide`,
  `chalk design --theme`. HTML playbook pages default to paper.

### Command line
- `chalk design book.json` opens a whole playbook.
- `chalk book book.json` prints a playbook file to PDF or HTML, paper by default.

### Defense
- Zone landmarks are handed out by rank, so no two defenders drop to the same
  spot; the two deepest safeties always split the field; fire zone sends five.

### Licence
- PolyForm Noncommercial 1.0.0 (was MIT).

## 0.5.0

**Series sets** — several series treated as one offense.

- `SeriesSet` groups series with an install week and a priority, and rolls them
  up: `install()` (every base before anybody's constraints), `to_script()`,
  `to_practice()` (one period per series), `to_call_sheet()`, `to_playbook()`,
  and an install-book HTML export.
- `balance()` reports run/pass, personnel spread, roles, and **answers per
  base**; `gaps()` reports what the system cannot answer yet — a base with no
  constraint, a series with nothing over the top, a one-sided set.
- Three new series: play action, screens, short yardage — the first two cover
  the plays added in 0.4.0, which the series catalog had not caught up with.
- Four stock systems in `catalog.systems`: base offense, spread, pro style and
  a one-week game plan.
- CLI: `chalk list systems`, `chalk system <name> --balance --out <dir>`.

## 0.4.0

**The catalog got the plays it was missing.** 37 concepts → 54.

- **Play action and the movement game** (`catalog.playaction`): boot, waggle,
  naked, keeper, PA cross, PA dagger, and a max-protect shot play. The catalog
  previously contained zero play-action passes despite having the machinery for
  them.
- **The screen game** (`catalog.screens`): RB slip, tunnel, bubble, jailbreak,
  middle, TE leak. `PlayType.SCREEN` existed and was unused.
- **RPOs** (`catalog.rpo`): bubble, glance, slant, pop and a gap-scheme arrow,
  each reading a different defender.
- **Left-handed formations**: eight new ones, built by mirroring rather than
  retyping coordinates, so the two sides cannot drift.
- `Formation.mirror()` and `Formation.player()`; `flip_side_name()` is now the
  one definition of the left/right name swap.
- One catalog registry: `catalog.play_builders()` and `catalog.all_plays()`.
  The CLI, the designer and the test sweep all read through it, so a new module
  is picked up everywhere at once.

Fixed: `screens.bubble` and `rpo.bubble` collided in the registry and silently
lost one of them — plays are keyed by bare name, and a test now enforces that
names are unique across modules. `Q.BOOT` was missing its mesh point.

Moved: `passing.rpo_bubble` → `rpo.bubble`.

## 0.3.x

- **Quarterback**: `QBPlan` with 11 actions, mesh points, and read progressions
  drawn as numbered discs. Fixed under-center formations that had the
  quarterback at shotgun depth with the backs ten yards deep.
- **Defense**: `DefensiveAssignment` with 9 roles and 11 zones, 10 coverages
  and a front, zone landmarks computed from the field spec and the hash. Fixed
  duplicate defensive labels that made label-keyed assignments overwrite each
  other, and two arrowhead markers that were referenced but never defined.
- **Blocking**: `Block` with 15 kinds and 14 whole-line schemes, drawn in
  playbook notation. Before this every lineman got an identical stub the
  renderer then skipped, so power, counter and zone drew as the same diagram.
- **Field levels**: NFL, college and high school hashes, switchable everywhere.
  The renderer had been using the college hash *separation* as a distance from
  the middle of the field.
- **The designer**: a single self-contained HTML file — drag players, draw
  routes, apply schemes and coverages, build progressions.
- Renamed from `gridiron` to `chalktalk` (the PyPI name was squatted).

## 0.1.0

Models, 32 formations, 23 defensive looks, 30 routes, 37 plays, adjustments,
scripted series, practice scripts, call sheets, wristbands, SVG and PDF output.
