# MIRA — Media Insights, Ratings & Analytics

> Self-hosted personal movie, TV & game library, IMDb sync engine, and analytics dashboard.

![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL%2016-4169E1?style=flat-square&logo=postgresql&logoColor=white)
![Redis](https://img.shields.io/badge/Redis%20%2B%20RQ-DC382D?style=flat-square&logo=redis&logoColor=white)
![React](https://img.shields.io/badge/React%20%2B%20TypeScript-61DAFB?style=flat-square&logo=react&logoColor=black)
![Docker Compose](https://img.shields.io/badge/Docker%20Compose-2496ED?style=flat-square&logo=docker&logoColor=white)

---

## Highlights

- **IMDb Sync**: Syncs both **Ratings** and **Watchlist** from your public IMDb profile (`p....` or `ur...`), with automatic daily scheduling or on-demand sync via incremental diff/merge.
- **Rich Analytics**: Precomputed dashboard metrics, rating distributions, genre breakdowns, timelines, and extreme-rating insights.
- **Lazy Poster Caching & Directors**: Posters load on demand into `mira_posters` without slowing down imports; missing directors enrich asynchronously via Wikidata SPARQL.
- **CSV & JSON Workflows**: Full **Merge** / **Replace** CSV imports and JSON/CSV library backups.

---

## Architecture

| Service | Role |
| :--- | :--- |
| `nginx` | Sole public entrypoint (`http://localhost:8080`), routing `/api/*` and `/health` to FastAPI and `/*` to React. |
| `frontend` | React + TypeScript + Tailwind + Recharts SPA served by unprivileged Nginx. |
| `api` | FastAPI + SQLAlchemy 2.x + Alembic migrations, lazy poster cache, and Prometheus `/metrics`. |
| `worker` | RQ background worker (`app.worker`) for IMDb syncs, CSV/JSON imports & exports, and Wikidata enrichment. |
| `scheduler` | Periodic loop (`app.scheduler`) polling `app_settings` for daily full syncs with a 1-hour retry cooldown. |
| `postgres` / `redis` | Internal-only (`backend_net`) storage with named volumes (`postgres_data`, `redis_data`, `mira_uploads`, `mira_exports`, `mira_posters`). |

---

## Quickstart

```bash
cp .env.example .env
docker compose up -d --build
```

Open **`http://localhost:8080`**.

Optional monitoring stack (Prometheus at `:9090`, Grafana at `:3000` with `admin` / `admin`):

```bash
docker compose --profile monitoring up -d --build
```

---

## IMDb Sync & Import

1. **Configure Settings**: Open **Settings**, paste your **IMDb Profile URL** (e.g. `https://www.imdb.com/user/p....` or `.../ur...`), enable automatic sync if desired, and save.
2. **Sync Anytime**:
   - **Jobs & Sync**: Choose **All (Ratings & Watchlist)**, **Ratings Only**, or **Watchlist Only** and click **Trigger IMDb Sync**.
   - **Ratings / Watchlist Panels**: Use the dedicated **Sync Ratings** or **Sync Watchlist** button directly in each view.
3. **CSV / JSON Backups**: Upload IMDb CSV exports or JSON backups in **Imports & Exports** using **Merge** or **Replace**.

---

## Operations & Docs

```bash
docker compose ps
docker compose logs -f api worker scheduler
docker compose exec -T api pytest -v
docker compose exec -T api ruff check --no-cache app tests
```
