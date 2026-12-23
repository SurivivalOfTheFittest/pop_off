# Build from the repo root:
#   gcloud builds submit --project=pop-oo-518416 --config=deploy/cloudrun/cloudbuild.yaml .
# Do not add a service-account key, .env, or data/.

FROM python:3.12-slim

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src
COPY config ./config
COPY dbt ./dbt

# Editable install keeps the SQL beside the package, and project_root()
# finds config/artists.yml by walking up from src/.
RUN pip install --no-cache-dir -e ".[dbt,warehouse]"

ENV POP_OFF_QUEENS_ROOT=/app \
    PYTHONUNBUFFERED=1

# Same command as scripts/run_daily.sh.
CMD ["python", "-m", "pop_off_queens", "run", "--refresh"]
