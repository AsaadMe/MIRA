# MIRA Architecture Notes

1. **Network Isolation**: `postgres` and `redis` attach only to `backend_net` (`internal: true`). Only `nginx` publishes a host port (`${APP_PORT:-8080}:80`). `api`, `worker`, and `scheduler` also attach to `frontend_net` for outbound DNS/HTTPS access.
2. **Shared Image, Separate Roles**: `api`, `worker`, and `scheduler` share `backend/Dockerfile` (multi-stage, non-root `mira` user) with different startup commands (`uvicorn`, `app.worker`, `app.scheduler`).
3. **Job Persistence**: Every RQ job is backed by a `background_jobs` row in PostgreSQL so job history survives Redis restarts.
4. **IMDb Provider Abstraction**: `app/providers/imdb.py` defines `IMDbProvider` and `PublicIMDbProvider`, which fetches all user ratings via IMDb's public GraphQL API (`https://api.graphql.imdb.com/`) using cursor pagination (`first=250`, `$after: String`) and `p....` → `ur...` profile resolution. `sync_service.py` applies an incremental diff/merge so unchanged titles and existing local metadata (`directors`, cached posters) are preserved. CSV import remains a first-class workflow for Watchlist and full backups.
5. **Lazy On-Demand Poster Caching**: Instead of downloading thousands of posters during import or sync, `GET /api/posters/{imdb_id}.jpg` caches each poster into the shared `mira_posters` volume on first view and updates `Movie.poster_url` to the local path.
