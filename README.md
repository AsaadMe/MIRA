<div align="center">

# MIRA — Media Insights, Ratings & Analytics

> Self-hosted personal movie, TV & game library, IMDb sync engine, and analytics dashboard.

![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL%2016-4169E1?style=flat-square&logo=postgresql&logoColor=white)
![Redis](https://img.shields.io/badge/Redis%20%2B%20RQ-DC382D?style=flat-square&logo=redis&logoColor=white)
![React](https://img.shields.io/badge/React%20%2B%20TypeScript-61DAFB?style=flat-square&logo=react&logoColor=black)
![Docker Compose](https://img.shields.io/badge/Docker%20Compose-2496ED?style=flat-square&logo=docker&logoColor=white)

<br />

<img src="docs/screenshots/dashboard-overview.webp" alt="MIRA Analytics Dashboard" width="90%" />

</div>

---

## Highlights

- **IMDb Sync**: Syncs both **Ratings** and **Watchlist** from your public IMDb profile (`p....` or `ur...`), with automatic daily scheduling or on-demand sync via incremental diff/merge.
- **Rich Analytics**: Precomputed dashboard metrics, rating distributions, genre breakdowns, activity heatmaps, Year in Review, and extreme-rating insights.
- **Taste Match & Lazy Posters**: Ranks watchlist picks by personal genre/director affinity; posters cache on demand into `mira_posters`, while directors enrich via Wikidata SPARQL.
- **CSV & JSON Workflows**: Full **Merge** / **Replace** CSV imports and JSON/CSV library backups.

<table>
  <tr>
    <td align="center" valign="middle" width="50%">
      <img src="docs/screenshots/what-to-watch.webp" alt="What to Watch Next — Taste Match" />
    </td>
    <td align="center" valign="middle" width="50%">
      <img src="docs/screenshots/ratings.webp" alt="Rated Titles Library" />
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <sub><strong>What to Watch Next</strong> — Watchlist picks ranked by your genre, director &amp; IMDb affinity.</sub>
    </td>
    <td align="center" valign="top" width="50%">
      <sub><strong>Rated Library</strong> — Fast search, filtering, infinite scroll, and on-demand IMDb sync.</sub>
    </td>
  </tr>
</table>

---

## System Design

| Component | Responsibility |
| :--- | :--- |
| **Web Client (`frontend`)** | React + TypeScript + Tailwind + Recharts SPA (Dashboard, What to Watch Next, Library, Jobs & Sync, Settings). |
| **API Gateway (`nginx`)** | Single public entrypoint (`:8080`) routing `/*` to the SPA and `/api/*`, `/health`, `/metrics` to FastAPI. |
| **API Server (`api`)** | FastAPI + SQLAlchemy 2.x handling library queries, Analytics & Taste Match, lazy poster caching, and job enqueueing. |
| **Background Worker (`worker`)** | RQ worker executing IMDb GraphQL syncs, CSV/JSON imports & exports, Wikidata enrichment, and snapshot refreshes. |
| **Scheduler (`scheduler`)** | Periodic loop polling `app_settings` to trigger daily full IMDb syncs with a 1-hour retry cooldown. |
| **Data & Cache (`postgres`, `redis`, Volumes)** | PostgreSQL (`media_items`, `user_ratings`, `watchlist_entries`, `analytics_snapshots`, `background_jobs`), Redis RQ, and `mira_posters`/`mira_uploads`/`mira_exports`. |

```mermaid
flowchart TB
    Client["Web Client - React + TypeScript SPA"] -->|"HTTP :8080"| Gateway["Nginx Reverse Proxy"]
    Gateway -->|"/* Static SPA"| Client
    Gateway -->|"/api/* & /health"| API

    subgraph App["Application Layer (FastAPI)"]
        API["REST API & Validation"]
        LibrarySvc["Library Search, Filters & Counts"]
        AnalyticsSvc["Analytics, Year in Review & Taste Match"]
        PosterSvc["Lazy Poster Cache Service"]
        API --> LibrarySvc
        API --> AnalyticsSvc
        API --> PosterSvc
    end

    subgraph Async["Async Job Pipeline"]
        Redis[("Redis + RQ Queue")]
        Worker["RQ Worker (Sync, Import/Export, Enrich)"]
        Scheduler["Scheduler (Daily Auto-Sync)"]
        API -->|"Enqueue Jobs"| Redis
        Scheduler -->|"Trigger Full Sync"| Redis
        Redis -->|"Dequeue"| Worker
    end

    subgraph Storage["Persistence & Storage"]
        DB[("PostgreSQL 16 (media_items, user_ratings, watchlist_entries, analytics_snapshots)")]
        Volumes[("Local Volumes (mira_posters, mira_uploads, mira_exports)")]
    end

    subgraph External["External Data Providers"]
        IMDb["IMDb GraphQL & Suggestion API"]
        Wikidata["Wikidata SPARQL"]
    end

    LibrarySvc -->|"Query & Paginate"| DB
    AnalyticsSvc -->|"Read Snapshot / Compute"| DB
    PosterSvc -->|"Read / Write .jpg"| Volumes
    PosterSvc -.->|"Fetch on First View"| IMDb

    Scheduler -->|"Read app_settings"| DB
    Worker -->|"Upsert Items & Refresh Snapshot"| DB
    Worker -->|"Read/Write Files"| Volumes
    Worker -.->|"Ratings & Watchlist Sync"| IMDb
    Worker -.->|"Batch Director Enrichment"| Wikidata
```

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

- Guide: [docs/guide.md](docs/guide.md)
- API reference: [docs/api-reference.md](docs/api-reference.md)
- Architecture notes: [docs/architecture.md](docs/architecture.md)
