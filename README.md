# MIRA — Media Insights, Ratings & Analytics

A lightweight, self-hosted personal movie & TV library and analytics platform built with **FastAPI, PostgreSQL, Redis + RQ workers, React + TypeScript, Nginx, and Docker Compose**.

## Architecture

- **Nginx (`nginx`)**: Sole public entry point (`http://localhost:8080`), routing `/api/*` and `/health` to FastAPI and `/*` to the React SPA.
- **Frontend (`frontend`)**: Multi-stage Node + unprivileged Nginx container serving the React + Tailwind + Recharts UI with selectable dark themes (*Film Noir*, *Prussian*, *Sandstone*).
- **API (`api`)**: FastAPI + SQLAlchemy 2.x + Alembic migrations + lazy on-demand poster caching + Prometheus `/metrics`.
- **Worker (`worker`)**: RQ worker sharing the backend codebase (`app.worker`) for async IMDb GraphQL syncs, CSV/JSON imports, exports, and Wikidata director enrichment.
- **Scheduler (`scheduler`)**: Lightweight loop (`app.scheduler`) polling `app_settings` to enqueue periodic IMDb ratings sync jobs with a 1-hour retry cooldown.
- **PostgreSQL 16 (`postgres`) & Redis 7 (`redis`)**: Isolated on an internal-only `backend_net` network with persistent named volumes (`postgres_data`, `redis_data`, `mira_uploads`, `mira_exports`, `mira_posters`).

## Quickstart

```bash
cp .env.example .env
docker compose up -d --build
```

Open `http://localhost:8080` in your browser.

### Optional Monitoring Profile (Prometheus + Grafana)

```bash
docker compose --profile monitoring up -d --build
```

- Prometheus: `http://localhost:9090`
- Grafana: `http://localhost:3000` (default `admin` / `admin`)

## Syncing & Importing IMDb Data

### Automatic Daily Ratings Sync (GraphQL)
1. Open **Settings** in MIRA and paste your **IMDb Profile URL** (e.g. `https://www.imdb.com/user/p....` or `.../ur...`).
2. Enable **automatic background synchronization** and save.
3. MIRA's scheduler triggers `task_imdb_sync` (`sync_type="ratings"`), which resolves `p....` profile IDs to `ur...`, paginates through all rated titles via IMDb's public GraphQL endpoint (`https://api.graphql.imdb.com/`), and performs an **incremental diff/merge**—adding new ratings, updating changed ratings, and preserving existing local directors, watchlist entries, and cached posters.
4. You can also run a manual sync anytime from **Jobs & Sync** → **Trigger IMDb Sync**.

### Manual CSV / JSON Import (Watchlist & Backups)
1. Export your **Ratings** or **Watchlist** CSV from IMDb.
2. Open **Imports & Exports** in MIRA, upload the CSV, and choose **Merge** (default) or **Replace**.
3. Imports complete immediately after database insertion, refresh analytics, and queue Wikidata director enrichment in the background. Posters are downloaded **lazily on demand** and cached in `mira_posters` when titles are viewed.

## Useful Operations

```bash
docker compose ps
docker compose logs -f api worker scheduler
docker compose exec -T api pytest -v
docker compose exec -T api ruff check --no-cache app tests
```
