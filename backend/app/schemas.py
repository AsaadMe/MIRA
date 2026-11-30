from datetime import date, datetime
import uuid
from pydantic import BaseModel, ConfigDict, Field


class MediaItemSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    imdb_id: str
    title: str
    release_year: int | None = None
    media_type: str
    runtime_minutes: int | None = None
    imdb_rating: float | None = None
    poster_url: str | None = None
    genres: list[str] = []
    user_rating: int | None = None
    rated_at: datetime | None = None
    in_watchlist: bool = False
    watchlist_added_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class MediaItemDetail(MediaItemSummary):
    original_title: str | None = None
    release_date: date | None = None
    imdb_vote_count: int | None = None
    plot: str | None = None
    directors: list[str] = []
    metadata_updated_at: datetime | None = None


class PaginatedMediaItems(BaseModel):
    items: list[MediaItemSummary]
    total: int
    page: int
    page_size: int
    total_pages: int


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    rq_job_id: str | None = None
    job_type: str
    status: str
    progress: dict | None = None
    result_summary: dict | None = None
    error_message: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None


class JobAccepted(BaseModel):
    job_id: uuid.UUID
    status: str = "queued"
    message: str


class SyncHistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sync_type: str
    status: str
    started_at: datetime
    completed_at: datetime | None = None
    items_found: int
    items_added: int
    items_updated: int
    items_removed: int
    error_message: str | None = None


class AppSettingsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    imdb_user_id: str | None = None
    imdb_profile_url: str | None = None
    auto_sync_enabled: bool = False
    sync_interval_hours: int = 24
    last_successful_sync_at: datetime | None = None


class AppSettingsUpdate(BaseModel):
    imdb_user_id: str | None = Field(default=None, max_length=64)
    imdb_profile_url: str | None = Field(default=None, max_length=500)
    auto_sync_enabled: bool = False
    sync_interval_hours: int = Field(default=24, ge=1, le=168)


class ExportRequest(BaseModel):
    dataset: str = Field(default="library", pattern="^(ratings|watchlist|library|backup)$")


class LibraryCounts(BaseModel):
    all: int
    movies: int
    tv_series: int
    video_game: int
    rated: int
    watchlist: int


class AnalyticsOverview(BaseModel):
    total_titles: int
    total_rated: int
    total_watchlist: int
    total_movies: int
    total_series: int
    total_games: int = 0
    avg_user_rating: float | None = None
    avg_imdb_rating: float | None = None
    total_runtime_minutes: int


class RatingBucket(BaseModel):
    rating: int
    count: int


class GenreStat(BaseModel):
    genre: str
    count: int
    avg_user_rating: float | None = None


class TimelinePoint(BaseModel):
    period: str
    count: int
    avg_rating: float | None = None


class IMDbSearchResult(BaseModel):
    imdb_id: str
    title: str
    release_year: int | None = None
    media_type: str = "movie"
    poster_url: str | None = None
    cast: str | None = None
