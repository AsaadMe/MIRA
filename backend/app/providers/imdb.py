import csv
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
import io
import json
import re
from typing import Any
from urllib.parse import quote

import httpx

from app.core.config import get_settings

IMDB_ID_RE = re.compile(r"^tt\d{5,12}$")
USER_ID_RE = re.compile(r"/user/((?:ur\d+|p\.[a-zA-Z0-9]+))")


class IMDbProviderError(Exception):
    """Base exception for IMDb provider failures."""


class IMDbUnavailableError(IMDbProviderError):
    """Raised when IMDb is unreachable or restricts automated access."""


@dataclass
class NormalizedTitleRecord:
    imdb_id: str
    title: str
    release_year: int | None = None
    release_date: date | None = None
    media_type: str = "movie"
    runtime_minutes: int | None = None
    imdb_rating: float | None = None
    imdb_vote_count: int | None = None
    genres: list[str] = field(default_factory=list)
    directors: list[str] = field(default_factory=list)
    poster_url: str | None = None
    plot: str | None = None
    user_rating: int | None = None
    rated_at: datetime | None = None
    added_at: datetime | None = None


def validate_imdb_id(raw_id: str | None) -> str:
    value = (raw_id or "").strip()
    if not IMDB_ID_RE.match(value):
        raise ValueError(f"Invalid IMDb ID: {raw_id!r}")
    return value


def extract_imdb_user_id(user_id: str | None, profile_url: str | None) -> str | None:
    for candidate in (user_id, profile_url):
        if not candidate or not candidate.strip():
            continue
        text = candidate.strip()
        match = USER_ID_RE.search(text)
        if match:
            return match.group(1)
        if re.match(r"^(?:ur\d+|p\.[a-zA-Z0-9]+)$", text) or candidate is user_id:
            return text
    return None


def normalize_media_type(raw_type: str | None) -> str:
    value = (raw_type or "movie").strip().lower()
    if any(k in value for k in ("video game", "videogame", "game")):
        return "video_game"
    if any(k in value for k in ("tv episode", "tvepisode", "episode")):
        return "tv_episode"
    if any(k in value for k in ("tv series", "tv mini", "series", "tvseries", "tv special")):
        return "tv_series"
    if "short" in value:
        return "short"
    if "video" in value:
        return "video"
    if "tv movie" in value or "tvmovie" in value:
        return "tv_movie"
    return "movie"


def _parse_int(val: Any) -> int | None:
    if val is None or val == "":
        return None
    try:
        return int(float(str(val).strip()))
    except (ValueError, TypeError):
        return None


def _parse_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        return float(str(val).strip())
    except (ValueError, TypeError):
        return None


def _parse_date(val: Any) -> date | None:
    if not val:
        return None
    text = str(val).strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(text[:10], fmt).date()
        except ValueError:
            continue
    return None


def _parse_datetime(val: Any) -> datetime | None:
    if not val:
        return None
    text = str(val).strip()
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        d = _parse_date(text)
        if d:
            return datetime(d.year, d.month, d.day, tzinfo=timezone.utc)
        return None


def _parse_genres(val: Any) -> list[str]:
    if not val:
        return []
    if isinstance(val, list):
        return [str(g).strip() for g in val if str(g).strip()]
    return [g.strip() for g in str(val).split(",") if g.strip()]


def parse_imdb_csv(content: str, dataset_type: str = "ratings") -> tuple[list[NormalizedTitleRecord], list[str]]:
    """Parse IMDb Ratings/Watchlist CSV or MIRA CSV export into normalized records."""
    reader = csv.DictReader(io.StringIO(content))
    if not reader.fieldnames:
        raise ValueError("CSV file is empty or missing headers.")

    records: dict[str, NormalizedTitleRecord] = {}
    errors: list[str] = []

    for idx, row in enumerate(reader, start=2):
        raw_id = row.get("Const") or row.get("imdb_id") or row.get("IMDb ID")
        try:
            imdb_id = validate_imdb_id(raw_id)
        except ValueError as exc:
            errors.append(f"Row {idx}: {exc}")
            continue

        title = (row.get("Title") or row.get("title") or "").strip()
        if not title:
            errors.append(f"Row {idx} ({imdb_id}): Missing title.")
            continue

        user_rating = _parse_int(row.get("Your Rating") or row.get("user_rating"))
        if user_rating is not None and not (1 <= user_rating <= 10):
            errors.append(f"Row {idx} ({imdb_id}): Rating {user_rating} out of 1-10 range.")
            user_rating = None

        rated_at = _parse_datetime(row.get("Date Rated") or row.get("rated_at"))
        added_at = _parse_datetime(row.get("Created") or row.get("added_at"))

        if dataset_type == "watchlist" and added_at is None:
            added_at = datetime.now(timezone.utc)

        records[imdb_id] = NormalizedTitleRecord(
            imdb_id=imdb_id,
            title=title,
            release_year=_parse_int(row.get("Year") or row.get("release_year")),
            release_date=_parse_date(row.get("Release Date") or row.get("release_date")),
            media_type=normalize_media_type(row.get("Title Type") or row.get("media_type")),
            runtime_minutes=_parse_int(row.get("Runtime (mins)") or row.get("runtime_minutes")),
            imdb_rating=_parse_float(row.get("IMDb Rating") or row.get("imdb_rating")),
            imdb_vote_count=_parse_int(row.get("Num Votes") or row.get("imdb_vote_count")),
            genres=_parse_genres(row.get("Genres") or row.get("genres")),
            directors=_parse_genres(row.get("Directors") or row.get("directors")),
            poster_url=(row.get("poster_url") or "").strip() or None,
            user_rating=user_rating,
            rated_at=rated_at,
            added_at=added_at,
        )

    return list(records.values()), errors


def parse_mira_json(content: str) -> dict[str, Any]:
    """Validate and parse a MIRA JSON backup payload."""
    data = json.loads(content)
    if not isinstance(data, dict) or ("media_items" not in data and "movies" not in data):
        raise ValueError("Invalid MIRA JSON backup: missing 'media_items' list.")
    return data


def fetch_poster_url(imdb_id: str, client: httpx.Client | None = None) -> str | None:
    """Fetch official poster URL from IMDb's public suggestion JSON endpoint."""
    url = f"https://v3.sg.media-imdb.com/suggestion/{imdb_id[0].lower()}/{imdb_id}.json"
    close_client = client is None
    http = client or httpx.Client(timeout=10)
    try:
        resp = http.get(url)
        if resp.status_code != 200:
            return None
        payload = resp.json()
        for item in payload.get("d", []):
            if item.get("id") == imdb_id:
                image_url = (item.get("i") or {}).get("imageUrl")
                if image_url:
                    return str(image_url)
    except (httpx.HTTPError, ValueError):
        return None
    finally:
        if close_client:
            http.close()
    return None


def fetch_directors_batch(imdb_ids: list[str], client: httpx.Client | None = None) -> dict[str, list[str]]:
    """Fetch directors for up to ~100 IMDb IDs via Wikidata SPARQL."""
    if not imdb_ids:
        return {}
    values_clause = " ".join(f'"{i}"' for i in imdb_ids if IMDB_ID_RE.match(i))
    if not values_clause:
        return {}
    query = (
        "SELECT ?imdb ?name WHERE { "
        f"VALUES ?imdb {{ {values_clause} }} "
        "?item wdt:P345 ?imdb . "
        "?item wdt:P57 ?director . "
        '?director rdfs:label ?name . FILTER(LANG(?name) = "en") '
        "}"
    )
    close_client = client is None
    http = client or httpx.Client(timeout=15)
    result: dict[str, list[str]] = {}
    try:
        resp = http.get(
            "https://query.wikidata.org/sparql",
            params={"query": query},
            headers={
                "Accept": "application/sparql-results+json",
                "User-Agent": "MIRA-SelfHosted/1.0",
            },
        )
        if resp.status_code != 200:
            return {}
        bindings = resp.json().get("results", {}).get("bindings", [])
        for row in bindings:
            imdb = row.get("imdb", {}).get("value")
            name = row.get("name", {}).get("value")
            if imdb and name:
                names = result.setdefault(imdb, [])
                if name not in names:
                    names.append(name)
    except (httpx.HTTPError, ValueError):
        return {}
    finally:
        if close_client:
            http.close()
    return result


def search_imdb_catalog(query: str, limit: int = 10) -> list[dict[str, Any]]:
    """Search IMDb's public suggestion endpoint for titles matching query."""
    cleaned = query.strip()
    if len(cleaned) < 2:
        return []
    prefix = next((ch.lower() for ch in cleaned if ch.isalnum()), "a")
    url = f"https://v3.sg.media-imdb.com/suggestion/{prefix}/{quote(cleaned)}.json"
    try:
        with httpx.Client(timeout=8) as client:
            resp = client.get(url)
            if resp.status_code != 200:
                return []
            payload = resp.json()
    except (httpx.HTTPError, ValueError):
        return []

    results: list[dict[str, Any]] = []
    for item in payload.get("d", []):
        imdb_id = str(item.get("id") or "")
        if not IMDB_ID_RE.match(imdb_id):
            continue
        title = item.get("l")
        if not title:
            continue
        results.append(
            {
                "imdb_id": imdb_id,
                "title": str(title),
                "release_year": _parse_int(item.get("y")),
                "media_type": normalize_media_type(item.get("qid") or item.get("q")),
                "poster_url": (item.get("i") or {}).get("imageUrl"),
                "cast": item.get("s"),
            }
        )
        if len(results) >= limit:
            break
    return results


IMDB_GRAPHQL_ENDPOINT = "https://api.graphql.imdb.com/"

IMDB_GRAPHQL_HEADERS = {
    "Content-Type": "application/json",
    "x-imdb-client-name": "imdb-web-next",
    "x-imdb-user-country": "US",
    "x-imdb-user-language": "en-US",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
    ),
}

PROFILE_QUERY = """
query Profile($id: ID!) {
    userProfile(input: { profileId: $id }) {
        userId
        nickName
    }
}
"""

RATINGS_QUERY = """
query UserRatings($userId: ID!, $first: Int!, $after: String) {
    userRatings(userId: $userId, first: $first, after: $after) {
        total
        pageInfo {
            hasNextPage
            endCursor
        }
        edges {
            node {
                userRating {
                    value
                    date
                }
                title {
                    id
                    titleText { text }
                    titleType { id isEpisode isSeries }
                    releaseYear { year }
                    runtime { seconds }
                    primaryImage { url }
                    ratingsSummary { aggregateRating }
                    genres { genres { text } }
                    series {
                        episodeNumber {
                            seasonNumber
                            episodeNumber
                        }
                        series {
                            id
                            titleText { text }
                            releaseYear { year }
                        }
                    }
                }
            }
        }
    }
}
"""

WATCHLIST_QUERY = """
query Watchlist($userId: ID!, $first: Int!, $after: ID) {
    predefinedList(classType: WATCH_LIST, userId: $userId) {
        id
        items(first: $first, after: $after) {
            total
            pageInfo {
                hasNextPage
                endCursor
            }
            edges {
                node {
                    createdDate
                    listItem {
                        __typename
                        ... on Title {
                            id
                            titleText { text }
                            titleType { id isEpisode isSeries }
                            releaseYear { year }
                            runtime { seconds }
                            primaryImage { url }
                            ratingsSummary { aggregateRating }
                            genres { genres { text } }
                        }
                    }
                }
            }
        }
    }
}
"""


class IMDbProvider:
    """Abstract interface for IMDb data retrieval."""

    supports_watchlist: bool = True

    def fetch_ratings(self, user_id: str) -> list[NormalizedTitleRecord]:
        raise NotImplementedError

    def fetch_watchlist(self, user_id: str) -> list[NormalizedTitleRecord]:
        raise NotImplementedError


def _parse_graphql_title(
    title_obj: dict[str, Any],
    *,
    user_rating: int | None = None,
    rated_at: datetime | None = None,
    added_at: datetime | None = None,
) -> NormalizedTitleRecord | None:
    """Convert an IMDb GraphQL Title object into a NormalizedTitleRecord."""
    try:
        imdb_id = validate_imdb_id(title_obj.get("id"))
    except ValueError:
        return None

    title = ((title_obj.get("titleText") or {}).get("text") or "").strip()
    if not title:
        return None

    title_type_obj = title_obj.get("titleType") or {}
    raw_type = title_type_obj.get("id")
    if raw_type:
        media_type = normalize_media_type(str(raw_type))
    elif title_type_obj.get("isEpisode"):
        media_type = "tv_episode"
    elif title_type_obj.get("isSeries"):
        media_type = "tv_series"
    else:
        media_type = "movie"

    runtime_seconds = _parse_int((title_obj.get("runtime") or {}).get("seconds"))
    runtime_minutes = round(runtime_seconds / 60) if runtime_seconds and runtime_seconds > 0 else None

    raw_genres = (title_obj.get("genres") or {}).get("genres") or []
    genres = [
        str(g["text"]).strip()
        for g in raw_genres
        if isinstance(g, dict) and g.get("text") and str(g["text"]).strip()
    ]

    poster_url = ((title_obj.get("primaryImage") or {}).get("url") or "").strip() or None

    return NormalizedTitleRecord(
        imdb_id=imdb_id,
        title=title,
        release_year=_parse_int((title_obj.get("releaseYear") or {}).get("year")),
        media_type=media_type,
        runtime_minutes=runtime_minutes,
        imdb_rating=_parse_float((title_obj.get("ratingsSummary") or {}).get("aggregateRating")),
        genres=genres,
        poster_url=poster_url,
        user_rating=user_rating,
        rated_at=rated_at,
        added_at=added_at,
    )


def _parse_graphql_rating_edge(edge: dict[str, Any]) -> NormalizedTitleRecord | None:
    """Convert a single IMDb GraphQL userRatings edge into a NormalizedTitleRecord."""
    node = (edge or {}).get("node") or {}
    title_obj = node.get("title") or {}
    rating_obj = node.get("userRating") or {}

    user_rating = _parse_int(rating_obj.get("value"))
    if user_rating is not None and not (1 <= user_rating <= 10):
        user_rating = None

    return _parse_graphql_title(
        title_obj,
        user_rating=user_rating,
        rated_at=_parse_datetime(rating_obj.get("date")),
    )


def _parse_graphql_watchlist_edge(edge: dict[str, Any]) -> NormalizedTitleRecord | None:
    """Convert a single IMDb GraphQL predefinedList WATCH_LIST edge into a NormalizedTitleRecord."""
    node = (edge or {}).get("node") or {}
    list_item = node.get("listItem") or {}
    if list_item.get("__typename") not in (None, "Title"):
        return None
    return _parse_graphql_title(
        list_item,
        added_at=_parse_datetime(node.get("createdDate")),
    )


class PublicIMDbProvider(IMDbProvider):
    """IMDb provider using IMDb's public GraphQL endpoint for user ratings and watchlist."""

    supports_watchlist: bool = True

    def __init__(self, timeout_seconds: int | None = None, default_page_size: int = 250) -> None:
        self.timeout = timeout_seconds or get_settings().imdb_sync_timeout_seconds
        self.default_page_size = default_page_size

    def _graphql(self, client: httpx.Client, query: str, variables: dict[str, Any]) -> dict[str, Any]:
        try:
            resp = client.post(
                IMDB_GRAPHQL_ENDPOINT,
                headers=IMDB_GRAPHQL_HEADERS,
                json={"query": query, "variables": variables},
            )
        except httpx.HTTPError as exc:
            raise IMDbUnavailableError(f"Network error contacting IMDb GraphQL: {exc}") from exc

        if resp.status_code in (202, 401, 403, 429, 503):
            raise IMDbUnavailableError(
                f"IMDb GraphQL returned HTTP {resp.status_code} (anti-bot/WAF or rate limit). "
                "You can still upload your IMDb CSV on the Imports & Exports page."
            )
        if resp.status_code != 200:
            raise IMDbUnavailableError(f"Unexpected IMDb GraphQL status {resp.status_code}.")

        try:
            payload = resp.json()
        except ValueError as exc:
            raise IMDbProviderError("Invalid JSON response from IMDb GraphQL.") from exc

        if payload.get("errors"):
            raise IMDbProviderError(f"IMDb GraphQL error: {payload['errors']}")

        data = payload.get("data")
        if not isinstance(data, dict):
            raise IMDbProviderError("IMDb GraphQL response missing 'data'.")
        return data

    def resolve_user_id(self, profile_or_user_id: str, client: httpx.Client | None = None) -> str:
        cleaned = (profile_or_user_id or "").strip()
        if not cleaned:
            raise IMDbProviderError("IMDb user ID or profile URL is not configured in Settings.")
        if cleaned.startswith("ur"):
            return cleaned

        close_client = client is None
        http = client or httpx.Client(timeout=self.timeout)
        try:
            data = self._graphql(http, PROFILE_QUERY, {"id": cleaned})
        finally:
            if close_client:
                http.close()

        profile = data.get("userProfile")
        if not isinstance(profile, dict) or not profile.get("userId"):
            raise IMDbProviderError(f"Could not resolve IMDb profile ID {cleaned!r}.")
        return str(profile["userId"])

    def _fetch_paginated(
        self,
        user_id: str,
        query: str,
        extract_connection: Any,
        parse_edge: Any,
        empty_error: str,
    ) -> list[NormalizedTitleRecord]:
        if not user_id or not user_id.strip():
            raise IMDbProviderError("IMDb user ID or profile URL is not configured in Settings.")

        deduped: dict[str, NormalizedTitleRecord] = {}
        after: str | None = None
        max_pages = 200

        with httpx.Client(timeout=self.timeout) as client:
            resolved_user_id = self.resolve_user_id(user_id, client=client)
            for _ in range(max_pages):
                variables: dict[str, Any] = {
                    "userId": resolved_user_id,
                    "first": self.default_page_size,
                }
                if after is not None:
                    variables["after"] = after

                data = self._graphql(client, query, variables)
                conn = extract_connection(data)
                if not isinstance(conn, dict):
                    raise IMDbProviderError(empty_error)

                edges = conn.get("edges") or []
                for edge in edges:
                    rec = parse_edge(edge)
                    if rec is not None:
                        deduped[rec.imdb_id] = rec

                page_info = conn.get("pageInfo") or {}
                has_next = bool(page_info.get("hasNextPage"))
                end_cursor = page_info.get("endCursor")
                if not has_next or not end_cursor or end_cursor == after or not edges:
                    break
                after = str(end_cursor)

        return list(deduped.values())

    def fetch_ratings(self, user_id: str) -> list[NormalizedTitleRecord]:
        return self._fetch_paginated(
            user_id=user_id,
            query=RATINGS_QUERY,
            extract_connection=lambda d: d.get("userRatings"),
            parse_edge=_parse_graphql_rating_edge,
            empty_error="IMDb returned no userRatings data (profile ratings may be private or unavailable).",
        )

    def fetch_watchlist(self, user_id: str) -> list[NormalizedTitleRecord]:
        return self._fetch_paginated(
            user_id=user_id,
            query=WATCHLIST_QUERY,
            extract_connection=lambda d: (d.get("predefinedList") or {}).get("items"),
            parse_edge=_parse_graphql_watchlist_edge,
            empty_error="IMDb returned no watchlist data (profile watchlist may be private or unavailable).",
        )
