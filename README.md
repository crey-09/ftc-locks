# FTC Locks

Unofficial, live: which FTC teams are mathematically guaranteed to advance from an event, and how many advancement spots are really left in a region. **FTC-Events is the source of truth.**

Standard-library Python plus a static site. A GitHub Actions cron fetches the FTC Events API, runs the engine and deploys plain JSON to GitHub Pages. The site never sees the API key.

## Try it without a key

```bash
python3 -m ftclocks.demo                       # writes made-up data to site/data
python3 -m http.server 8765 --directory site   # open http://localhost:8765
python3 -m unittest -v                         # includes the brute-force safety test
```

## Real data

1. Get a free key at https://ftc-api.firstinspires.org.
2. Locally: put the username and key in `.env` (gitignored), then run `python3 -m ftclocks.build`
3. On GitHub: add the secrets `FTC_API_USER` and `FTC_API_KEY`, and set Pages → Source to **GitHub Actions**.
4. N (advancing spots) comes from the API's `slots`. To override it, set `config.json` → `n_spots` (event code → spots). Events without N show no locks.

To replay last season (the gate before going public), copy `config.json` with `"season": 2025`, fill in N per event, then run `python3 -m ftclocks.replay --config config.2025.json`. It exits 1 on any false lock or false elimination.

## Layout

| File | Job |
|---|---|
| `ftclocks/points.py` | Point values and the qualification-rank curve |
| `ftclocks/engine.py` | cur / floor / ceil, pool(N), lock and elimination tests, statuses |
| `ftclocks/playoffs.py` | Playoff places from match results |
| `ftclocks/region.py` | Three-event limit, home region, already advanced, region summary |
| `ftclocks/api.py` | API client: Basic auth, If-Modified-Since cache |
| `ftclocks/adapt.py` | **Every** raw API field name. Check this file against live responses first |
| `ftclocks/build.py` | Fetch → compute → `site/data/**.json` |
| `ftclocks/replay.py` | Replay finished events phase by phase |
| `tests/test_safety.py` | Tries every outcome of 3,000 random small events; fails on any false lock |

## How the engine stays safe

It follows the spec's lock test (sum of the N smallest needs > pool(N)) and elimination test, with ties going against the team. It adds two tightenings that cannot cause a false lock:

- Awards are tracked per award, so one team can take at most one place of each award (a team cannot win both 1st and 2nd Think). This holds whatever the answer to open question 1.
- After alliance selection, playoff floor and ceiling come from the places still open. For example, once 4th place is decided, the other three alliances are guaranteed at least 10.

`tests/test_safety.py` checks this by brute force, and a deliberately broken pool makes it fail.

## Chance to advance (model estimate)

"% of lock" is exact math. **"Chance"** is a guess: `ftclocks/chance.py` simulates the rest of the event 2,000 times and counts how often each contender takes a spot. Where the two disagree, the math wins (locked = 100%, eliminated = 0%).

Each run plays out alliance selection (if not done), playoff finishes and every judged-award place not yet announced, then ranks contenders with slot passing. How strongly picks, playoffs and each award lean toward higher-ranked teams is fitted on last season:

```bash
python3 -m ftclocks.history --season 2025     # download finished 2025-26 events (~3,000 API calls, cached)
python3 -m ftclocks.fit --season 2025         # fit on every other event -> ftclocks/model.json
python3 -m ftclocks.calibrate --season 2025 --report docs/calibration.md   # check on the rest
```

[docs/calibration.md](docs/calibration.md) has the latest check: Brier scores against simple baselines, and a reliability table (of teams given about 70%, how many actually advanced). No chances are shown while qualification matches are still running, since the model needs final rankings.

**Chance to make State** (region page, team page): `ftclocks/season.py` plays out every remaining entry-level event in the region in date order, 1,000 times. Teams that advance early are skipped at their later events. Each team's strength comes from its rank normal scores at events so far this season, shrunk toward average (ranks at one event correlate only about 0.37 with the next). Events with no posted N use an estimate from this season's spots per registered team in the region (shown as "~6"). The season check in docs/calibration.md is calibrated through the middle of the range but overconfident above about 80%.

Limits: the API has nothing about judging (notebooks, interviews), so award odds come only from rank and playoff finish. Declined advancement slots are not modeled.

## Assumptions to check (all marked `VERIFY` in code)

| Item | Where | Current assumption |
|---|---|---|
| Qualification-rank curve | `points.py` | FRC-style inverse-erf curve, α = 1.07, scaled 7 × … + 9 (1st = 16) |
| Points-eligible awards (A211) | `points.py` | Think, Connect, Innovate, Control, Motivate, Design, places 1–3 |
| Later-round pick value | `points.py`, `adapt.py` | Round 2 picks count on from A+1 in alliance order |
| Playoff format | `playoffs.py` | Double elimination; finals: first to 2 wins |
| Awards ceremony done | `adapt.py` | Done once Inspire 1st is posted (it is announced last) |
| Advancement list timing | `adapt.py` | Official list from v2 `/advancement/{event}` used only after the event's end date |
| Out-of-region events count toward the 3? | `region.py` | Only events in the tracked region are known |

## Spec open questions → config

| Question | Effect | Control |
|---|---|---|
| One judged award per team? | Tighter pool and ceilings | `rules.one_award_per_team` (default `false`, the safe choice) |
| Is N in the API? | Yes: `slots` in v2 `/{season}/advancement/{event}` | `n_spots` in config overrides it |
| Alliance count and size by event size | Pre-selection pool | `rules.alliance_size`; alliance count is read from the API once posted, 4 before then |
| Same-day events at two venues | Already-advanced skipping | Treated as unknown (not skipped) |

## Hosting notes

- The 5-minute cron runs all day, but exits after one cheap events call unless a region event is live. GitHub can delay scheduled runs by several minutes.
- `site/data` and the API cache are kept in `actions/cache`, so data never goes into git history. If the cache is evicted, the next run rebuilds everything.
- Routes are hash-based (`#/event/2026/USINQ1`), so GitHub Pages needs no 404 tricks.
