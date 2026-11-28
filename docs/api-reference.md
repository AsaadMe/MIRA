# API Reference

All endpoints are served under `/api` via Nginx (`http://localhost:8080`), except `/health` and `/metrics`.

---

## Library & Posters

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/api/movies` | Paginated library search & filter (`q`, `media_type`, `genre`, `year_min`, `year_max`, `min_rating`, `in_watchlist`, `rated_only`, `sort_by`, `sort_dir`, `page`, `page_size`). |
| `GET` | `/api/movies/counts` | Live counts for sidebar categories (`all`, `movies`, `tv_series`, `video_game`, `rated`, `watchlist`). |
| `GET` | `/api/movies/{movie_id}` | Full title detail including directors, plot, and metadata timestamps. |
| `GET` | `/api/genres` | Sorted list of all genres in the local library. |
| `GET` | `/api/imdb/search?q=...` | Read-only live search against IMDb's public suggestion endpoint. |
| `GET` | `/api/posters/{filename}` | Serves cached poster JPEG (`tt\d{5,12}.jpg`), downloading lazily on first request. |

---

## Sync & Enrichment

| Method | Path | Description |
| :--- | :--- | :--- |
| `POST` | `/api/sync/imdb?sync_type=full` | Queues `task_imdb_sync` (`sync_type`: `full`, `ratings`, or `watchlist`). Returns `202` or `409` if already running. |
| `POST` | `/api/movies/enrich-posters` | Queues poster & director background enrichment (`202`). |
| `GET` | `/api/sync/history` | Recent `SyncHistory` runs (`limit` 1–100). |

---

## Import & Export

| Method | Path | Description |
| :--- | :--- | :--- |
| `POST` | `/api/import/csv` | Multipart upload (`file`, `dataset_type`: `ratings`\|`watchlist`, `mode`: `merge`\|`replace`, `confirm_replace`). |
| `POST` | `/api/import/json` | Multipart JSON backup upload (`file`, `mode`, `confirm_replace`). |
| `POST` | `/api/export/csv` | Queues CSV export (`dataset`: `ratings`\|`watchlist`\|`library`\|`backup`). |
| `POST` | `/api/export/json` | Queues JSON export (`dataset`: `ratings`\|`watchlist`\|`library`\|`backup`). |
| `GET` | `/api/export/{job_id}/download` | Downloads completed export file. |

---

## Analytics

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/api/analytics/dashboard` | Unified dashboard payload (`overview`, `ratings`, `genres`, `timeline`, `insights`, `activity_calendar`, `watchlist_picks`, `years`, `year_summary`). Optional `?year=YYYY` filters to a single year. |
| `GET` | `/api/analytics/overview` | Overview summary metrics (rated titles & watchlist count). |
| `GET` | `/api/analytics/ratings` | Personal rating distribution (`1`–`10`). |
| `GET` | `/api/analytics/genres` | Top genres with counts and average personal ratings. |
| `GET` | `/api/analytics/timeline` | Monthly rating counts and averages. |
| `GET` | `/api/analytics/insights` | Deep statistical trivia, streaks, decades, extreme clubs, and director stats. |
| `POST` | `/api/analytics/refresh` | Queues `task_refresh_analytics` (`202`). |

---

## Jobs, Settings & Operations

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/api/jobs` | Recent `BackgroundJob` records (`limit` 1–200). |
| `GET` | `/api/jobs/{job_id}` | Single job status & `result_summary` / `error_message`. |
| `GET` | `/api/settings` | Current `AppSettings` (IMDb profile URL, auto-sync, interval, last sync timestamp). |
| `PUT` | `/api/settings` | Updates `AppSettings`. |
| `GET` | `/health` | Database & Redis connectivity check. |
| `GET` | `/metrics` | Prometheus metrics endpoint. |
