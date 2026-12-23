# Pop Off

Pop Off scores 35 pop artists against each other on a 0–100 scale. The published site is a frozen snapshot: [mahi-pop-off.web.app](https://mahi-pop-off.web.app), dated 20 December 2026. The daily Cloud Scheduler job is paused, and the Mac 11pm job is not loaded.

The tracked artists are in [`config/artists.yml`](config/artists.yml). The weights are in [`config/weights.yml`](config/weights.yml). How the score is built is in [docs/methodology.md](docs/methodology.md) and on the site's Methodology page.

## What the score uses

The ranking shows raw values. The score uses percentile ranks of those values among the tracked artists that day.

| Component | Weight | Raw value |
| --- | --- | --- |
| Streaming reach | 26.32% | Daily streams and monthly listeners |
| Momentum | 21.05% | Percent change in monthly listeners before the snapshot |
| Streams per listener | 21.05% | Daily streams divided by monthly listeners |
| Song performance | 15.79% | The larger of the recent single's stream share and the biggest other lead song's stream share |
| Catalogue engagement | 10.53% | Share of streams left after the single and the biggest older track |
| TikTok sounds | 5.26% | TikTok videos on singles from the past four calendar months |

A metric is scored only when every tracked artist has it. If a component cannot be scored, it drops for everyone and the remaining weights are rescaled to 100%. Missing values are not filled in. TikTok is the conditional input: on a collected day, an artist with no eligible single scores as no videos; one unread sound page drops TikTok for the whole set.

Seven- and 28-day growth can join streaming reach when every artist has that exact lag. Likes are stored and shown. They are not scored. YouTube daily average views are stored, and they join social heat only when every tracked artist has them. Twelve artists have no Kworb YouTube page, so YouTube is out of the current score. Spotify is a same-run lookup for the current single. The API payload is discarded after matching. Follower counts are not fetched or stored.

Monthly listeners come from Kworb's public listeners table, matched by Spotify artist ID. Past listener days come from Internet Archive captures of that same table.

## Pipeline

1. Python fetches the public Kworb and TikTok pages and writes the day's rows to BigQuery.
2. Python scores the warehouse and writes `fct_engagement_index`.
3. dbt rebuilds the same mart on its own. A full run stops if the two scores disagree.
4. Python writes Rankings and Sounds from the mart.
5. Firebase Hosting serves the static site.

The Cloud Run job and the Mac launchd job are both off. A manual `run` still updates BigQuery. It does not publish the website. After a warehouse update, rebuild the pages locally and deploy Hosting if you want the live site to change.

Scheduling, the Cloud Run job, and the warehouse path are in [docs/orchestration.md](docs/orchestration.md). That note still describes how the jobs were set up. It does not mean they are running now.

## Setup

Python 3.11 or newer. The warehouse is BigQuery project `pop-oo-518416`, dataset `pop_off_queens`.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev,dbt]"
cp .env.example .env
```

Set `GOOGLE_CLOUD_PROJECT` in `.env`. Sign in with application-default credentials:

```bash
gcloud auth application-default login
```

`BQ_DATASET` defaults to `pop_off_queens`. Do not put a key file or `.env` in the repo. Optional Spotify keys let the run look up the current single. Optional YouTube keys are listed in `.env.example`. Neither is required if the saved single phrases still match the Kworb pages.

## Commands

```bash
python -m pop_off_queens run
python -m pop_off_queens report
python -m pop_off_queens static
```

`run` fetches the public pages, scores the warehouse, checks the dbt mart, and rewrites Rankings and Sounds.

`report` rebuilds the score and those two pages from the warehouse without fetching again.

`static` rewrites Methodology and About. Daily runs leave those pages, and the shared images, unchanged.

`--refresh` ignores today's HTTP cache. `--no-wayback` skips archived listener captures. `--skip-dbt` keeps the Python mart and does not run the dbt check. The default run fails if the Python score and the dbt mart disagree.

Preview the site locally:

```bash
python3 -m http.server 8765 --bind 127.0.0.1 --directory dashboard
```

Publish the current `dashboard/` folder:

```bash
firebase deploy --only hosting
```

`scripts/run_daily.sh` runs `python -m pop_off_queens run --refresh`. `scripts/install_schedule.sh` can load that job on this Mac. Leave both unused while the project is paused.

Tests: `pytest`.

## Repo

| Path | What it is |
| --- | --- |
| `src/pop_off_queens/` | Fetch, parse, score, and page generation |
| `dbt/` | Independent SQL mart and data-quality tests |
| `dashboard/` | Published Rankings, Sounds, Methodology, and About |
| `config/` | Artists, weights, TikTok profiles, and TikTok sounds |
| `deploy/cloudrun/` | Cloud Run job definition |
| `docs/` | Methodology and orchestration |

The ranking is [`dashboard/index.html`](dashboard/index.html). The top bar also opens Sounds, Methodology, and About. [`dashboard/engagement_index.csv`](dashboard/engagement_index.csv) is the same mart filtered to the published scheme. Artist photos for the site live in `dashboard/stickers/artists/`.

Raw HTML stays in `data/`, which is gitignored. The warehouse tables live in BigQuery. The site publishes aggregates, not a catalogue dump.
