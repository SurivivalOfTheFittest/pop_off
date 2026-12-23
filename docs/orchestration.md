# Running it

The daily command is:

```bash
python -m pop_off_queens run
```

That fetches Kworb, reloads the snapshot date, rebuilds the mart, and rewrites `dashboard/index.html` and `dashboard/sounds.html`. Methodology and About are static. Add `--refresh` to ignore today's HTTP cache. Add `--no-wayback` to skip archived listener captures. Add `--skip-dbt` to keep the Python mart and not run the dbt mirror.

The installed schedule is 23:00 local time, every day. On this Mac that is launchd, loaded by:

```bash
scripts/install_schedule.sh
```

That writes `~/Library/LaunchAgents/com.popoffqueens.daily.plist` and starts the job at 11:00pm. The job is `scripts/run_daily.sh`, which runs `python -m pop_off_queens run --refresh` and appends to `data/logs/run-YYYY-MM-DD.log`. A second fire the same evening skips if one is already going. Reloading a date replaces that partition. If the Mac is asleep at 11:00pm, launchd runs the job when it wakes.

The same clock as a cron line, from the repo root:

```cron
0 23 * * * /bin/bash /path/to/pop_off_queens/scripts/run_daily.sh
```

## What is installed where

Local, which is the default:

- Python ingestion writes BigQuery dataset `pop_off_queens`, unless `BQ_DATASET` is set.
- `src/pop_off_queens/sql/int_artist_daily.sql` builds the artist-day view.
- `score.py` writes `fct_engagement_index`. This is the tested specification.
- If `dbt` is on the venv path, `dbt build` runs with `dbt/profiles.yml` (`type: bigquery`) and the run fails if the dbt mart disagrees with the Python scores.

## On GCP, without Composer

Cloud Scheduler fires once a day at 23:00 in the timezone you set on the scheduler, the same clock as the Mac launchd job. That one trigger starts a Cloud Run Job. The container runs the same command as `scripts/run_daily.sh`:

```bash
python -m pop_off_queens run --refresh
```

BigQuery is the warehouse. Python writes the raw tables and the scored mart. dbt rebuilds `fct_engagement_index` in the same dataset. The table is `{project}.{BQ_DATASET}.fct_engagement_index`. `BQ_DATASET` defaults to `pop_off_queens`. A rerun of one `snapshot_date` replaces that day. The table is partitioned on `snapshot_date` and clustered on `artist_key`. The first run creates the dataset and the tables. Parsing Kworb and TikTok still happens in the job, because a BigQuery scheduled query cannot fetch those pages. `dbt/profiles.yml` is `type: bigquery`.

Composer is skipped because it bills a cluster all month. This job bills for the minutes it runs.

The cloud job is `pop-off-queens-daily` in `us-central1`, project `pop-oo-518416`. Cloud Scheduler starts it at 23:00 America/New_York. The container runs as `pop-off-queens-runner@pop-oo-518416.iam.gserviceaccount.com` and writes the same BigQuery dataset. The image is `us-central1-docker.pkg.dev/pop-oo-518416/pop-off/daily:latest`, built from `deploy/cloudrun/Dockerfile`.

The cloud job updates BigQuery. It does not rewrite the HTML on this Mac. To refresh the pages from the mart, run `python -m pop_off_queens report` here. Optional Spotify and YouTube keys stay out of the job yaml.

Rebuild and redeploy after a code change:

```bash
gcloud builds submit --project=pop-oo-518416 --config=deploy/cloudrun/cloudbuild.yaml .
gcloud run jobs replace deploy/cloudrun/job.yaml --region us-central1 --project pop-oo-518416
```

## Dashboard

`dashboard/index.html` is the ranking. The same top bar opens `sounds.html`, `methodology.html`, and `about.html`. Daily `run` and `report` rewrite Rankings and Sounds only. Methodology and About stay unchanged unless `python -m pop_off_queens static` is run on purpose. Shared images and crop settings are left in place. Each daily page is aggregates: the index, the component scores, the sound counts, and the listener series. It is not a raw dump. The published site is Firebase Hosting at `https://mahi-pop-off.web.app`.

`dashboard/engagement_index.csv` is the same mart filtered to the primary scheme, which is the file you would drop into Power BI. In Looker Studio, connect the BigQuery mart `fct_engagement_index` and filter `scheme = 'primary'`.

The listener chart connects observed days only. Gaps are days the Internet Archive did not capture. They are not estimates, and they are not index history.

## Credentials

Copy `.env.example`. `GOOGLE_CLOUD_PROJECT` is required. Sign in with `gcloud auth application-default login`. Spotify credentials, if set, are used only to look up the current single during the run. The payload is discarded afterwards. Follower counts are not fetched or stored. A YouTube Data API key is the path to a Chappell Roan view velocity Kworb does not publish.

Kworb's robots file allows the pages this project requests. The client waits between requests, identifies itself, and caches the day. Raw HTML stays in `data/`, which is gitignored. The warehouse is BigQuery. Do not publish a raw catalogue dump.
