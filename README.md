# Second Break

**Open any team, see what changed, and check the games behind it.**

Second Break is a basketball analytics dashboard covering college and the NBA. It links players across recruiting, college, the draft combine and the pros, and shows the games behind each number. It is a static site: Python and SQL prepare the data, and plain JavaScript draws the pages.

![Team page with record, ratings and a comparison of the last five games with the previous five](docs/images/team.png)

| Compare players across levels | Explore an NBA season |
| --- | --- |
| ![Player comparison chart](docs/images/players.png) | ![NBA Lab scatter plot and table](docs/images/nba-lab.png) |

[Phone layout](docs/images/mobile.png)

**[Try the live demo](https://chris-dunevant.github.io/Second-Break-public/)** with invented teams and players.

A private beta is running with invited testers. [Contact me on GitHub](https://github.com/Chris-Dunevant) for access.

## What it answers

- **What changed for this team?** The last five games against the previous five, with the normal range for a change that size.
- **How do transfers perform?** Movers compared with similar players who stayed.
- **How often do ranked recruits reach the NBA?** See the [recruiting memo](docs/RECRUIT_REVIEW.md).
- **What should a coach review next?** See the [Denver film brief](docs/DENVER_REVIEW.md).

## How it works

| Step | Code |
| --- | --- |
| Source database, checks and migrations (SQLite) | `dev.py`, `pipeline.py`, `migrations/`, `sql/` |
| Imports checked against recorded SHA-256 fingerprints | `boxes.py`, `nba_feed.py`, `nba_lab.py`, `history.py`, `current.py` |
| Analytics tables and exports (DuckDB) | `research.py` |
| Page assembly and data bundles | `dashboard_data.py`, `nba_bundle.py`, `team_home.py` |
| Dashboard (no framework) | `dashboard.*`, `home.*`, `nba.*` and the other `.js` files |
| Release with a backup and file-by-file verification | `publish_nba.py` |
| Demo with invented data | `demo.py` |

Choices that shaped it:

- **Players are joined by ID and checked evidence**, not by name alone.
- **Missing is not zero.** Unknown outcomes stay in the denominator and are reported.
- **Unfinished seasons are kept out** of completed follow-up groups.
- **Totals are compared across sources**, and disagreements are shown instead of silently fixed.

## Try the demo

**[Open the live demo](https://chris-dunevant.github.io/Second-Break-public/)**. Every team, player and game in it is invented.

To build it yourself, no source database or third-party packages are needed (Python 3.11+):

```sh
python demo.py
python -m http.server 9100 --bind 127.0.0.1 --directory demo-site
```

Open `http://127.0.0.1:9100/` for the team page (with "What changed?"), player comparison, NBA Lab and Methods and definitions. The other tabs need real data, so the demo hides them.

## Run the tests

You need Python 3.11 or newer. `requirements.txt` is needed for the full pipeline and test suite (`duckdb`, `pillow`, `playwright`, `tzdata`), not for building the demo itself.

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
playwright install chromium
python -m unittest discover -s tests
```

Tests that need the source data skip themselves. The `tests/qa_*.py` files check a finished build, many of them in a browser. They need generated data that is not included here.

## What is not included

This repository contains code, not a dataset, so it can build the demo but **not the full dashboard**. The databases, downloaded files, player photos and team logos are left out because their publishers' terms apply. So are the lists that go with them: `legacy.json`, `historical_schools.csv` and everything under `media/`. Automation for the live server is also left out. The screenshots come from an edition without photos or logos.

## More detail

- [Metric definitions](docs/DEFINITIONS.md)
- [SQL guide, coverage and sources](docs/NBA_SQL_Guide.md)
- [NBA Lab](docs/NBA_LAB.md)
- [Scouting](docs/SCOUTING.md)
- [NBA season feed](docs/NBA_FEED.md)

## Credits and rights

Data sources are credited in the [SQL guide](docs/NBA_SQL_Guide.md#sources-and-updates). Many of the NBA and college files come from [sportsdataverse](https://github.com/sportsdataverse).

Second Break is an independent project. It is not affiliated with or endorsed by the NBA, the NCAA, or any team, school or data provider. Names and marks belong to their owners.

No license has been granted for reuse of this code.
