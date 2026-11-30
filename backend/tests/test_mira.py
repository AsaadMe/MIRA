import pytest

from app.models import AnalyticsSnapshot, AppSettings, BackgroundJob, MediaItem, UserRating, WatchlistEntry
from app.providers.imdb import (
    IMDbProvider,
    IMDbUnavailableError,
    NormalizedTitleRecord,
    PublicIMDbProvider,
    extract_imdb_user_id,
    normalize_media_type,
    parse_imdb_csv,
    validate_imdb_id,
)
from app.services.analytics_service import get_overview, get_rating_distribution
from app.services.import_export_service import import_csv_data, import_json_backup, export_json_file
from app.services.sync_service import apply_watchlist_records, run_imdb_sync

SAMPLE_RATINGS_CSV = """Const,Your Rating,Date Rated,Title,URL,Title Type,IMDb Rating,Runtime (mins),Year,Genres,Num Votes,Release Date
tt0111161,10,2024-01-15,The Shawshank Redemption,https://www.imdb.com/title/tt0111161/,movie,9.3,142,1994,"Drama",2900000,1994-09-23
tt0468569,9,2024-02-20,The Dark Knight,https://www.imdb.com/title/tt0468569/,movie,9.0,152,2008,"Action, Crime, Drama",2800000,2008-07-18
tt0903747,10,2024-03-10,Breaking Bad,https://www.imdb.com/title/tt0903747/,tvSeries,9.5,49,2008,"Crime, Drama, Thriller",2100000,2008-01-20
"""

SAMPLE_WATCHLIST_CSV = """Const,Title,Title Type,IMDb Rating,Runtime (mins),Year,Genres,Created
tt1375666,Inception,movie,8.8,148,2010,"Action, Sci-Fi",2024-04-01
tt0111161,The Shawshank Redemption,movie,9.3,142,1994,"Drama",2024-04-02
"""


def test_validate_imdb_id():
    assert validate_imdb_id("tt0111161") == "tt0111161"
    with pytest.raises(ValueError):
        validate_imdb_id("invalid-id")


def test_extract_user_id_and_media_types():
    assert (
        extract_imdb_user_id(None, "https://www.imdb.com/user/p.u72pgqf6pycm5d3rpwcgirck2e")
        == "p.u72pgqf6pycm5d3rpwcgirck2e"
    )
    assert extract_imdb_user_id("ur12345", "https://www.imdb.com/user/p.other") == "ur12345"
    assert normalize_media_type("Video Game") == "video_game"
    assert normalize_media_type("TV Episode") == "tv_episode"
    assert normalize_media_type("TV Series") == "tv_series"
    assert normalize_media_type("Short") == "short"
    assert normalize_media_type("Movie") == "movie"


def test_parse_imdb_csv_and_dedup():
    dup_csv = SAMPLE_RATINGS_CSV + 'tt0111161,9,2024-01-16,The Shawshank Redemption,,movie,9.3,142,1994,"Drama",2900000,1994-09-23\n'
    records, errors = parse_imdb_csv(dup_csv, dataset_type="ratings")
    assert errors == []
    assert len(records) == 3
    shawshank = next(r for r in records if r.imdb_id == "tt0111161")
    assert shawshank.user_rating == 9


def test_import_merge_and_replace(db_session):
    res1 = import_csv_data(db_session, SAMPLE_RATINGS_CSV, dataset_type="ratings", mode="merge")
    assert res1["added"] == 3
    assert db_session.query(MediaItem).count() == 3

    # Merge a new single rating preserves existing 3
    extra_csv = 'Const,Your Rating,Date Rated,Title,Title Type,Year,Genres\ntt0133093,9,2024-05-01,The Matrix,movie,1999,"Action, Sci-Fi"\n'
    import_csv_data(db_session, extra_csv, dataset_type="ratings", mode="merge")
    assert db_session.query(UserRating).count() == 4

    # Replace ratings leaves only 1 active UserRating, while keeping MediaItem rows
    import_csv_data(db_session, extra_csv, dataset_type="ratings", mode="replace")
    assert db_session.query(UserRating).count() == 1
    assert db_session.query(MediaItem).count() == 4


def test_watchlist_removal_preserves_movie_and_rating(db_session):
    import_csv_data(db_session, SAMPLE_RATINGS_CSV, dataset_type="ratings", mode="merge")
    records, _ = parse_imdb_csv(SAMPLE_WATCHLIST_CSV, dataset_type="watchlist")
    apply_watchlist_records(db_session, records, remove_missing=True)
    db_session.commit()
    assert db_session.query(WatchlistEntry).count() == 2

    # Remove tt0111161 from watchlist; movie & rating must remain intact
    reduced = [r for r in records if r.imdb_id != "tt0111161"]
    _, _, removed = apply_watchlist_records(db_session, reduced, remove_missing=True)
    db_session.commit()
    assert removed == 1
    assert db_session.query(WatchlistEntry).count() == 1
    shawshank = db_session.query(MediaItem).filter_by(imdb_id="tt0111161").one()
    assert shawshank.user_rating is not None
    assert shawshank.user_rating.rating == 10


def test_analytics_calculations(db_session):
    import_csv_data(db_session, SAMPLE_RATINGS_CSV, dataset_type="ratings", mode="merge")
    ov = get_overview(db_session)
    assert ov.total_titles == 3
    assert ov.total_rated == 3
    assert ov.total_movies == 2
    assert ov.total_series == 1
    assert ov.avg_user_rating == 9.67

    dist = get_rating_distribution(db_session)
    counts = {b.rating: b.count for b in dist}
    assert counts[10] == 2
    assert counts[9] == 1


def test_failed_imdb_sync_does_not_corrupt_data(db_session):
    import_csv_data(db_session, SAMPLE_RATINGS_CSV, dataset_type="ratings", mode="merge")

    class FailingProvider(IMDbProvider):
        def fetch_ratings(self, user_id: str) -> list[NormalizedTitleRecord]:
            raise IMDbUnavailableError("Blocked by IMDb")

        def fetch_watchlist(self, user_id: str) -> list[NormalizedTitleRecord]:
            raise IMDbUnavailableError("Blocked by IMDb")

    with pytest.raises(IMDbUnavailableError):
        run_imdb_sync(db_session, provider=FailingProvider(), sync_type="full")

    assert db_session.query(MediaItem).count() == 3
    assert db_session.query(UserRating).count() == 3


def test_json_backup_roundtrip(db_session, tmp_path, monkeypatch):
    monkeypatch.setenv("EXPORT_DIR", str(tmp_path))
    from app.core.config import get_settings

    get_settings.cache_clear()
    import_csv_data(db_session, SAMPLE_RATINGS_CSV, dataset_type="ratings", mode="merge")
    filename = export_json_file(db_session, dataset="backup", job_id="testjob")
    content = (tmp_path / filename).read_text(encoding="utf-8")
    res = import_json_backup(db_session, content, mode="replace")
    assert res["processed"] == 3
    assert db_session.query(MediaItem).count() == 3

    # Legacy JSON backups with top-level "movies" key remain supported
    legacy_content = content.replace('"media_items":', '"movies":', 1)
    legacy_res = import_json_backup(db_session, legacy_content, mode="merge")
    assert legacy_res["processed"] == 3


def test_api_movies_search_filter_and_sync_endpoints(client, db_session):
    import_csv_data(db_session, SAMPLE_RATINGS_CSV, dataset_type="ratings", mode="merge")

    resp = client.get("/api/media-items?q=Dark&media_type=movie")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 1
    assert data["items"][0]["imdb_id"] == "tt0468569"

    # Trigger sync returns 202 and blocks overlapping sync with 409
    sync_resp = client.post("/api/sync/imdb")
    assert sync_resp.status_code == 202
    assert "job_id" in sync_resp.json()

    dup_resp = client.post("/api/sync/imdb")
    assert dup_resp.status_code == 409

    health_resp = client.get("/health")
    assert health_resp.status_code == 200


def test_imdb_search_endpoint(client, monkeypatch):
    monkeypatch.setattr(
        "app.api.routes.search_imdb_catalog",
        lambda q, limit=10: [
            {
                "imdb_id": "tt1375666",
                "title": "Inception",
                "release_year": 2010,
                "media_type": "movie",
                "poster_url": "https://example.com/inception.jpg",
                "cast": "Leonardo DiCaprio",
            }
        ],
    )
    search_resp = client.get("/api/imdb/search?q=Inception")
    assert search_resp.status_code == 200
    assert search_resp.json()[0]["imdb_id"] == "tt1375666"


def test_deep_analytics_insights_endpoint(client, db_session):
    csv_with_dirs = (
        "Const,Your Rating,Date Rated,Title,Title Type,IMDb Rating,Runtime (mins),Year,Genres,Directors\n"
        'tt0111161,10,2024-01-15,The Shawshank Redemption,movie,9.3,142,1994,"Drama","Frank Darabont"\n'
        'tt0120689,9,2024-01-20,The Green Mile,movie,8.6,189,1999,"Crime, Drama","Frank Darabont"\n'
        'tt0468569,9,2024-02-20,The Dark Knight,movie,9.0,152,2008,"Action, Crime, Drama","Christopher Nolan"\n'
        'tt0903747,10,2024-03-10,Breaking Bad,tvSeries,9.5,49,2008,"Crime, Drama, Thriller",""\n'
    )
    import_csv_data(db_session, csv_with_dirs, dataset_type="ratings", mode="merge")
    resp = client.get("/api/analytics/dashboard")
    assert resp.status_code == 200
    data = resp.json()["insights"]
    assert data["empty"] is False
    assert data["stats"]["count"] == 4
    assert data["extreme_clubs"]["ten_club"]["count"] == 2
    assert data["imdb_comparison"]["paired_count"] == 4
    assert data["activity"]["active_days"] == 4
    assert data["directors"]["available"] is True
    assert data["directors"]["favorites"][0]["director"] == "Frank Darabont"
    assert db_session.get(AnalyticsSnapshot, 1) is not None
    assert "computed_at" in data

    refresh_resp = client.post("/api/analytics/refresh")
    assert refresh_resp.status_code == 202
    assert "job_id" in refresh_resp.json()


def test_local_poster_serving_and_validation(client, tmp_path, monkeypatch):
    poster_dir = tmp_path / "posters"
    poster_dir.mkdir()
    monkeypatch.setenv("POSTER_DIR", str(poster_dir))
    from app.core.config import get_settings

    get_settings.cache_clear()
    (poster_dir / "tt0111161.jpg").write_bytes(b"fake-jpeg-bytes")

    ok = client.get("/api/posters/tt0111161.jpg")
    assert ok.status_code == 200
    assert ok.content == b"fake-jpeg-bytes"

    bad = client.get("/api/posters/invalid.jpg")
    assert bad.status_code == 400

    monkeypatch.setattr("app.api.routes._cache_poster_locally", lambda *args, **kwargs: None)
    missing = client.get("/api/posters/tt9999999.jpg")
    assert missing.status_code == 404


def test_graphql_provider_resolves_profile_and_parses_ratings(monkeypatch):
    calls = []

    class FakeResp:
        def __init__(self, status_code, payload):
            self.status_code = status_code
            self._payload = payload

        def json(self):
            return self._payload

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, headers=None, json=None):
            calls.append((url, json))
            q = json["query"]
            if "userProfile" in q:
                assert json["variables"]["id"] == "p.u72pgqf6pycm5d3rpwcgirck2e"
                return FakeResp(200, {"data": {"userProfile": {"userId": "ur99887766", "nickName": "Tester"}}})
            assert json["variables"]["userId"] == "ur99887766"
            after = json["variables"].get("after")
            if after is None:
                return FakeResp(
                    200,
                    {
                        "data": {
                            "userRatings": {
                                "total": 2,
                                "pageInfo": {"hasNextPage": True, "endCursor": "cursor-page-2"},
                                "edges": [
                                    {
                                        "node": {
                                            "userRating": {"value": 9, "date": "2026-11-20T14:30:00.000Z"},
                                            "title": {
                                                "id": "tt1375666",
                                                "titleText": {"text": "Inception"},
                                                "titleType": {"id": "movie", "isEpisode": False, "isSeries": False},
                                                "releaseYear": {"year": 2010},
                                                "runtime": {"seconds": 8880},
                                                "primaryImage": {"url": "https://m.media-amazon.com/inception.jpg"},
                                                "ratingsSummary": {"aggregateRating": 8.8},
                                                "genres": {"genres": [{"text": "Action"}, {"text": "Sci-Fi"}]},
                                            },
                                        }
                                    }
                                ],
                            }
                        }
                    },
                )
            assert after == "cursor-page-2"
            return FakeResp(
                200,
                {
                    "data": {
                        "userRatings": {
                            "total": 2,
                            "pageInfo": {"hasNextPage": False, "endCursor": None},
                            "edges": [
                                {
                                    "node": {
                                        "userRating": {"value": 10, "date": "2026-11-21"},
                                        "title": {
                                            "id": "tt0903747",
                                            "titleText": {"text": "Breaking Bad"},
                                            "titleType": {"id": "tvSeries", "isEpisode": False, "isSeries": True},
                                            "releaseYear": {"year": 2008},
                                            "runtime": {"seconds": 2940},
                                            "primaryImage": None,
                                            "ratingsSummary": {"aggregateRating": 9.5},
                                            "genres": {"genres": [{"text": "Crime"}, {"text": "Drama"}]},
                                        },
                                    }
                                },
                            ],
                        }
                    }
                },
            )

    monkeypatch.setattr("app.providers.imdb.httpx.Client", FakeClient)

    provider = PublicIMDbProvider()
    records = provider.fetch_ratings("p.u72pgqf6pycm5d3rpwcgirck2e")
    assert len(calls) == 3
    assert len(records) == 2
    inc = next(r for r in records if r.imdb_id == "tt1375666")
    assert inc.title == "Inception"
    assert inc.release_year == 2010
    assert inc.runtime_minutes == 148
    assert inc.genres == ["Action", "Sci-Fi"]
    assert inc.user_rating == 9
    assert inc.imdb_rating == 8.8
    assert inc.poster_url == "https://m.media-amazon.com/inception.jpg"
    bb = next(r for r in records if r.imdb_id == "tt0903747")
    assert bb.media_type == "tv_series"
    assert bb.runtime_minutes == 49


def test_incremental_sync_preserves_local_metadata_and_diffs_ratings(client, db_session):
    import_csv_data(db_session, SAMPLE_RATINGS_CSV, dataset_type="ratings", mode="merge")
    shawshank = db_session.query(MediaItem).filter_by(imdb_id="tt0111161").one()
    shawshank.poster_url = "/api/posters/tt0111161.jpg"
    shawshank.directors = "Frank Darabont"
    db_session.commit()

    db_session.add(
        AppSettings(id=1, imdb_user_id="p.u72pgqf6pycm5d3rpwcgirck2e", auto_sync_enabled=True, sync_interval_hours=24)
    )
    db_session.commit()

    class MockGraphQLProvider(IMDbProvider):
        supports_watchlist = False

        def fetch_ratings(self, user_id: str) -> list[NormalizedTitleRecord]:
            return [
                # Unchanged rating (10, same UTC date) -> should NOT overwrite local poster or directors or count as updated
                NormalizedTitleRecord(
                    imdb_id="tt0111161",
                    title="The Shawshank Redemption",
                    release_year=1994,
                    media_type="movie",
                    genres=["Drama"],
                    poster_url="https://m.media-amazon.com/new-shawshank.jpg",
                    user_rating=10,
                    rated_at=shawshank.user_rating.rated_at,
                ),
                # Changed rating (9 -> 8) -> should count as updated
                NormalizedTitleRecord(
                    imdb_id="tt0468569",
                    title="The Dark Knight",
                    release_year=2008,
                    media_type="movie",
                    genres=["Action", "Crime", "Drama"],
                    user_rating=8,
                    rated_at=shawshank.user_rating.rated_at,
                ),
                # Brand new rating -> should count as added
                NormalizedTitleRecord(
                    imdb_id="tt0133093",
                    title="The Matrix",
                    release_year=1999,
                    media_type="movie",
                    genres=["Action", "Sci-Fi"],
                    poster_url="https://m.media-amazon.com/matrix.jpg",
                    user_rating=9,
                    rated_at=shawshank.user_rating.rated_at,
                ),
            ]

    history = run_imdb_sync(db_session, provider=MockGraphQLProvider(), sync_type="ratings")
    assert history.status == "completed"
    assert history.items_found == 3
    assert history.items_added == 1
    assert history.items_updated == 1

    db_session.refresh(shawshank)
    assert shawshank.poster_url == "/api/posters/tt0111161.jpg"
    assert shawshank.directors == "Frank Darabont"
    dk = db_session.query(MediaItem).filter_by(imdb_id="tt0468569").one()
    assert dk.user_rating.rating == 8

    # API list endpoint exposes local lazy poster path even before download
    resp = client.get("/api/media-items?q=Matrix")
    assert resp.status_code == 200
    assert resp.json()["items"][0]["poster_url"] == "/api/posters/tt0133093.jpg"


def test_scheduler_enqueues_daily_ratings_sync_and_avoids_duplicate_storm(db_session, monkeypatch):
    from unittest.mock import MagicMock
    from app import scheduler

    db_session.add(
        AppSettings(id=1, imdb_user_id="p.u72pgqf6pycm5d3rpwcgirck2e", auto_sync_enabled=True, sync_interval_hours=24)
    )
    db_session.commit()

    monkeypatch.setattr(scheduler, "SessionLocal", lambda: db_session)
    monkeypatch.setattr(db_session, "close", lambda: None)
    fake_rq_job = MagicMock()
    fake_rq_job.id = "rq-sched-1"
    fake_queue = MagicMock()
    fake_queue.enqueue.return_value = fake_rq_job
    monkeypatch.setattr("app.queue.get_queue", lambda: fake_queue)

    scheduler.check_and_enqueue_sync()
    jobs = db_session.query(BackgroundJob).filter_by(job_type="imdb_sync").all()
    assert len(jobs) == 1
    assert fake_queue.enqueue.call_args.kwargs["sync_type"] == "full"

    # Even if that job fails immediately, scheduler won't re-enqueue within 1 hour
    jobs[0].status = "failed"
    db_session.commit()
    scheduler.check_and_enqueue_sync()
    assert db_session.query(BackgroundJob).filter_by(job_type="imdb_sync").count() == 1


def test_graphql_provider_parses_watchlist(monkeypatch):
    calls = []

    class FakeResp:
        def __init__(self, status_code, payload):
            self.status_code = status_code
            self._payload = payload

        def json(self):
            return self._payload

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, headers=None, json=None):
            calls.append(json)
            q = json["query"]
            if "userProfile" in q:
                return FakeResp(200, {"data": {"userProfile": {"userId": "ur99887766", "nickName": "Tester"}}})
            assert "predefinedList" in q
            assert json["variables"]["userId"] == "ur99887766"
            after = json["variables"].get("after")
            if after is None:
                return FakeResp(
                    200,
                    {
                        "data": {
                            "predefinedList": {
                                "id": "ls051877308",
                                "items": {
                                    "total": 2,
                                    "pageInfo": {"hasNextPage": True, "endCursor": "wl-cursor-2"},
                                    "edges": [
                                        {
                                            "node": {
                                                "createdDate": "2024-12-13T06:53:59Z",
                                                "listItem": {
                                                    "__typename": "Title",
                                                    "id": "tt0035093",
                                                    "titleText": {"text": "Mrs. Miniver"},
                                                    "titleType": {"id": "movie", "isEpisode": False, "isSeries": False},
                                                    "releaseYear": {"year": 1942},
                                                    "runtime": {"seconds": 8040},
                                                    "primaryImage": {"url": "https://m.media-amazon.com/miniver.jpg"},
                                                    "ratingsSummary": {"aggregateRating": 7.6},
                                                    "genres": {"genres": [{"text": "Drama"}, {"text": "War"}]},
                                                },
                                            }
                                        }
                                    ],
                                },
                            }
                        }
                    },
                )
            assert after == "wl-cursor-2"
            return FakeResp(
                200,
                {
                    "data": {
                        "predefinedList": {
                            "id": "ls051877308",
                            "items": {
                                "total": 2,
                                "pageInfo": {"hasNextPage": False, "endCursor": None},
                                "edges": [
                                    {
                                        "node": {
                                            "createdDate": "2024-12-14T08:00:00Z",
                                            "listItem": {
                                                "__typename": "Title",
                                                "id": "tt0075404",
                                                "titleText": {"text": "The Ascent"},
                                                "titleType": {"id": "movie", "isEpisode": False, "isSeries": False},
                                                "releaseYear": {"year": 1977},
                                                "runtime": {"seconds": 6660},
                                                "primaryImage": None,
                                                "ratingsSummary": {"aggregateRating": 8.2},
                                                "genres": {"genres": [{"text": "Drama"}]},
                                            },
                                        }
                                    }
                                ],
                            },
                        }
                    }
                },
            )

    monkeypatch.setattr("app.providers.imdb.httpx.Client", FakeClient)

    provider = PublicIMDbProvider()
    assert provider.supports_watchlist is True
    records = provider.fetch_watchlist("p.u72pgqf6pycm5d3rpwcgirck2e")
    assert len(calls) == 3
    assert len(records) == 2
    assert records[0].imdb_id == "tt0035093"
    assert records[0].runtime_minutes == 134
    assert records[0].genres == ["Drama", "War"]
    assert records[0].added_at is not None
    assert records[1].imdb_id == "tt0075404"


def test_full_and_watchlist_sync(db_session):
    db_session.add(AppSettings(id=1, imdb_profile_url="https://www.imdb.com/user/ur153430170/"))
    db_session.commit()

    class MockDualProvider(IMDbProvider):
        supports_watchlist = True

        def fetch_ratings(self, user_id: str) -> list[NormalizedTitleRecord]:
            return [
                NormalizedTitleRecord(
                    imdb_id="tt0111161",
                    title="The Shawshank Redemption",
                    release_year=1994,
                    media_type="movie",
                    user_rating=10,
                )
            ]

        def fetch_watchlist(self, user_id: str) -> list[NormalizedTitleRecord]:
            return [
                NormalizedTitleRecord(
                    imdb_id="tt0035093",
                    title="Mrs. Miniver",
                    release_year=1942,
                    media_type="movie",
                )
            ]

    full_hist = run_imdb_sync(db_session, provider=MockDualProvider(), sync_type="full")
    assert full_hist.status == "completed"
    assert full_hist.items_found == 2
    assert full_hist.items_added == 2
    assert db_session.query(WatchlistEntry).count() == 1

    # Watchlist-only sync removes missing watchlist items without touching ratings
    class MockWatchlistShrink(MockDualProvider):
        def fetch_watchlist(self, user_id: str) -> list[NormalizedTitleRecord]:
            return []

    wl_hist = run_imdb_sync(db_session, provider=MockWatchlistShrink(), sync_type="watchlist")
    assert wl_hist.status == "completed"
    assert wl_hist.items_removed == 1
    assert db_session.query(WatchlistEntry).count() == 0
    assert db_session.query(MediaItem).filter_by(imdb_id="tt0111161").one().user_rating.rating == 10


def test_watchlist_does_not_affect_analytics_and_library_counts(client, db_session):
    from app.services.analytics_service import get_genre_stats, get_overview

    import_csv_data(db_session, SAMPLE_RATINGS_CSV, dataset_type="ratings", mode="merge")
    before_ov = get_overview(db_session)
    before_genres = {g.genre: g.count for g in get_genre_stats(db_session, limit=50)}

    # Add an unrated watchlist-only title with a unique genre
    import_csv_data(
        db_session,
        "Const,Title,URL,Title Type,IMDb Rating,Runtime (mins),Year,Genres,Num Votes,Created\n"
        "tt9990001,Watchlist Only Film,https://www.imdb.com/title/tt9990001/,movie,8.0,110,2024,\"Western, Drama\",500,2024-01-01\n",
        dataset_type="watchlist",
        mode="merge",
    )

    after_ov = get_overview(db_session)
    after_genres = {g.genre: g.count for g in get_genre_stats(db_session, limit=50)}

    assert after_ov.total_watchlist == 1
    assert after_ov.total_rated == before_ov.total_rated
    assert after_ov.total_movies == before_ov.total_movies
    assert after_ov.total_series == before_ov.total_series
    assert after_genres == before_genres

    counts_resp = client.get("/api/media-items/counts")
    assert counts_resp.status_code == 200
    assert counts_resp.json() == {
        "all": 4,
        "movies": 3,
        "tv_series": 1,
        "video_game": 0,
        "rated": 3,
        "watchlist": 1,
    }


def test_dashboard_activity_taste_match_and_year_in_review(client, db_session):
    import_csv_data(db_session, SAMPLE_RATINGS_CSV, dataset_type="ratings", mode="merge")
    import_csv_data(
        db_session,
        "Const,Title,URL,Title Type,IMDb Rating,Runtime (mins),Year,Genres,Num Votes,Created\n"
        "tt9990002,Watchlist Pick Drama,https://www.imdb.com/title/tt9990002/,movie,8.6,120,2024,\"Drama, Crime\",1000,2024-05-01\n",
        dataset_type="watchlist",
        mode="merge",
    )

    all_resp = client.get("/api/analytics/dashboard")
    assert all_resp.status_code == 200
    data = all_resp.json()
    assert len(data["activity_calendar"]["heatmap"]) == 365
    assert len(data["activity_calendar"]["day_of_week"]) == 7
    assert len(data["watchlist_picks"]) == 1
    assert data["watchlist_picks"][0]["imdb_id"] == "tt9990002"
    assert 2024 in data["years"]

    year_resp = client.get("/api/analytics/dashboard?year=2024")
    assert year_resp.status_code == 200
    ydata = year_resp.json()
    assert ydata["year_summary"]["year"] == 2024
    assert ydata["year_summary"]["total_rated"] == 3
    assert len(ydata["year_summary"]["top_rated"]) == 3
    assert len(ydata["year_summary"]["worst_rated"]) == 3
    assert ydata["year_summary"]["worst_rated"][0]["imdb_id"] == "tt0468569"

    # Year snapshot is cached in AnalyticsSnapshot(id=2024) and reused across refreshes if hash matches
    snap_2024 = db_session.get(AnalyticsSnapshot, 2024)
    assert snap_2024 is not None
    assert "fingerprint" in snap_2024.payload
    from app.services.analytics_service import refresh_analytics_cache

    refresh_analytics_cache(db_session)
    year_resp_2 = client.get("/api/analytics/dashboard?year=2024")
    assert year_resp_2.status_code == 200
    assert year_resp_2.json()["computed_at"] == ydata["computed_at"]

    # Adding a new rating in 2024 changes the fingerprint and invalidates/recomputes 2024
    import_csv_data(
        db_session,
        'Const,Your Rating,Date Rated,Title,Title Type,Year,Genres\ntt0133093,9,2024-06-01,The Matrix,movie,1999,"Action, Sci-Fi"\n',
        dataset_type="ratings",
        mode="merge",
    )
    year_resp_3 = client.get("/api/analytics/dashboard?year=2024")
    assert year_resp_3.status_code == 200
    assert year_resp_3.json()["year_summary"]["total_rated"] == 4
    assert year_resp_3.json()["computed_at"] != ydata["computed_at"]
