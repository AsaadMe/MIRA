# Developer Guide

MIRA (*Media Insights, Ratings & Analytics*) is a modular-monolith web application for managing personal movie, TV, and game libraries, syncing with IMDb, and computing personal analytics.

---

## Repository Layout

```text
├── compose.yaml               # Service orchestration (nginx, frontend, api, worker, scheduler, postgres, redis)
├── backend/
│   ├── Dockerfile             # Multi-stage Python 3.15 image shared by api, worker, and scheduler
│   ├── alembic/               # Database schema migrations
│   ├── app/
│   │   ├── main.py            # FastAPI app, /health, /metrics, /api router
│   │   ├── api/routes.py      # REST endpoints
│   │   ├── models.py          # SQLAlchemy 2.0 ORM models
│   │   ├── schemas.py         # Pydantic request/response schemas
│   │   ├── providers/imdb.py  # IMDb GraphQL (ratings + watchlist), Suggestion API, Wikidata SPARQL
│   │   ├── services/          # sync_service, analytics_service, import_export_service
│   │   ├── tasks.py           # RQ job functions
│   │   ├── worker.py          # RQ worker entrypoint
│   │   └── scheduler.py       # Periodic sync polling loop
│   └── tests/                 # Pytest suite (SQLite in-memory + mocked external/queue boundaries)
├── frontend/
│   ├── nginx.conf             # SPA fallback (try_files -> /index.html)
│   └── src/
│       ├── App.tsx            # Responsive layout, clean URL routing (pushState), sidebar counts
│       ├── api.ts             # Typed fetch client
│       ├── types.ts           # Shared TypeScript interfaces
│       ├── theme.ts           # Dark theme switcher (Film Noir, Prussian, Sandstone)
│       └── pages/             # DashboardPage, TasteMatchPage, LibraryPage, ImportExportPage, JobsSyncPage, SettingsPage
└── nginx/                     # Reverse proxy routing /api/*, /health, /metrics -> api, /* -> frontend
```

---

## Local Development & Verification

Start the full stack:

```bash
cp .env.example .env
docker compose up -d --build
```

Run backend tests and linter inside the `api` container:

```bash
docker compose exec -T api pytest -v
docker compose exec -T api ruff check --no-cache app tests
```

Run frontend typecheck & production build locally:

```bash
cd frontend && npm run build
```

---

## Core Subsystems

### 1. Data Model ([models.py](../backend/app/models.py))
- **Title metadata (`MediaItem`, `Genre`, `MediaItemGenre`)** is decoupled from **user state (`UserRating`, `WatchlistEntry`)**. Removing an item from the watchlist deletes only `WatchlistEntry`, never `MediaItem` or `UserRating`.
- **`BackgroundJob` & `SyncHistory`** persist RQ job and sync state in PostgreSQL.
- **`AnalyticsSnapshot` (`id=1`)** stores precomputed All-Time analytics JSON for instant dashboard loads.

### 2. IMDb Sync & Metadata Enrichment ([imdb.py](../backend/app/providers/imdb.py), [sync_service.py](../backend/app/services/sync_service.py))
- `PublicIMDbProvider` queries `https://api.graphql.imdb.com/`:
  - Resolves `p....` profile IDs to `ur...` user IDs via `PROFILE_QUERY`.
  - Paginates `userRatings` (`$after: String`, `first=250`) and `predefinedList(classType: WATCH_LIST)` (`$after: ID`, `first=250`).
- `run_imdb_sync()` supports `full`, `ratings`, and `watchlist` syncs using incremental diff/merge, preserving local `directors` and cached `/api/posters/{imdb_id}.jpg` paths.
- **Lazy posters**: `GET /api/posters/{imdb_id}.jpg` downloads and caches posters into `mira_posters` on first view.
- **Directors**: `task_enrich_directors` queries Wikidata SPARQL (`P345` → `P57`) in chunks of 100.

### 3. Analytics & Recommendations ([analytics_service.py](../backend/app/services/analytics_service.py))
- Overview counts (`total_movies`, `total_series`, `total_games`), genre stats, rating distributions, timelines, and deep insights join on `UserRating` so unrated watchlist items never skew rating analytics.
- `get_activity_calendar()` builds the 365-day / full-year daily grid and day-of-week stats.
- `get_watchlist_recommendations()` scores unrated watchlist items using Bayesian-shrunk genre affinity, director affinity, and IMDb rating calibration.
- `get_dashboard_payload(db, year)` serves the cached snapshot for All-Time or computes a year-scoped **Year in Review** (`top_rated`, `worst_rated`, `top_genres`, `top_directors`).

### 4. Background Workers & Scheduler ([tasks.py](../backend/app/tasks.py), [scheduler.py](../backend/app/scheduler.py))
- `api`, `worker`, and `scheduler` share `backend/Dockerfile` with different startup commands.
- `scheduler` polls `app_settings` every 60s and enqueues `task_imdb_sync(sync_type="full")` when `auto_sync_enabled=true` and `sync_interval_hours` has elapsed, with a 1-hour cooldown after recent attempts.
