from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
import hashlib
import logging
import math
from statistics import mean, median, multimode, stdev, variance

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models import AnalyticsSnapshot, Genre, MediaItem, MediaItemGenre, UserRating, WatchlistEntry
from app.schemas import AnalyticsOverview, GenreStat, RatingBucket, TimelinePoint

logger = logging.getLogger(__name__)


def _year_bounds(year: int | None) -> tuple[datetime, datetime] | None:
    if year is None:
        return None
    return datetime(year, 1, 1, tzinfo=timezone.utc), datetime(year + 1, 1, 1, tzinfo=timezone.utc)


def get_overview(db: Session, year: int | None = None) -> AnalyticsOverview:
    bounds = _year_bounds(year)
    rating_filters = [UserRating.rated_at >= bounds[0], UserRating.rated_at < bounds[1]] if bounds else []

    total_rated = db.scalar(select(func.count(UserRating.id)).where(*rating_filters)) or 0
    total_watchlist = db.scalar(select(func.count(WatchlistEntry.id))) or 0
    rated_by_type = dict(
        db.execute(
            select(MediaItem.media_type, func.count(MediaItem.id))
            .join(UserRating, UserRating.media_item_id == MediaItem.id)
            .where(MediaItem.media_type.in_(["movie", "tv_series", "video_game"]), *rating_filters)
            .group_by(MediaItem.media_type)
        ).all()
    )
    total_movies = rated_by_type.get("movie", 0)
    total_series = rated_by_type.get("tv_series", 0)
    total_games = rated_by_type.get("video_game", 0)
    avg_user = db.scalar(select(func.avg(UserRating.rating)).where(*rating_filters))
    avg_imdb = db.scalar(
        select(func.avg(MediaItem.imdb_rating))
        .join(UserRating, UserRating.media_item_id == MediaItem.id)
        .where(MediaItem.imdb_rating.is_not(None), *rating_filters)
    )
    total_runtime = (
        db.scalar(
            select(func.coalesce(func.sum(MediaItem.runtime_minutes), 0))
            .join(UserRating, UserRating.media_item_id == MediaItem.id)
            .where(*rating_filters)
        )
        or 0
    )

    return AnalyticsOverview(
        total_titles=total_rated,
        total_rated=total_rated,
        total_watchlist=total_watchlist,
        total_movies=total_movies,
        total_series=total_series,
        total_games=total_games,
        avg_user_rating=round(float(avg_user), 2) if avg_user is not None else None,
        avg_imdb_rating=round(float(avg_imdb), 2) if avg_imdb is not None else None,
        total_runtime_minutes=int(total_runtime),
    )


def get_rating_distribution(db: Session, year: int | None = None) -> list[RatingBucket]:
    bounds = _year_bounds(year)
    stmt = select(UserRating.rating, func.count(UserRating.id))
    if bounds:
        stmt = stmt.where(UserRating.rated_at >= bounds[0], UserRating.rated_at < bounds[1])
    rows = db.execute(stmt.group_by(UserRating.rating)).all()
    counts = {r: c for r, c in rows}
    return [RatingBucket(rating=i, count=counts.get(i, 0)) for i in range(1, 11)]


def get_genre_stats(db: Session, limit: int = 12, year: int | None = None) -> list[GenreStat]:
    bounds = _year_bounds(year)
    stmt = (
        select(
            Genre.name,
            func.count(MediaItemGenre.media_item_id),
            func.avg(UserRating.rating),
        )
        .join(MediaItemGenre, MediaItemGenre.genre_id == Genre.id)
        .join(UserRating, UserRating.media_item_id == MediaItemGenre.media_item_id)
    )
    if bounds:
        stmt = stmt.where(UserRating.rated_at >= bounds[0], UserRating.rated_at < bounds[1])
    rows = db.execute(
        stmt.group_by(Genre.name)
        .order_by(func.count(MediaItemGenre.media_item_id).desc())
        .limit(limit)
    ).all()
    return [
        GenreStat(
            genre=name,
            count=count,
            avg_user_rating=round(float(avg_r), 2) if avg_r is not None else None,
        )
        for name, count, avg_r in rows
    ]


def get_ratings_timeline(db: Session, year: int | None = None) -> list[TimelinePoint]:
    bounds = _year_bounds(year)
    stmt = select(UserRating).where(UserRating.rated_at.is_not(None))
    if bounds:
        stmt = stmt.where(UserRating.rated_at >= bounds[0], UserRating.rated_at < bounds[1])
    ratings = db.scalars(stmt.order_by(UserRating.rated_at.asc())).all()
    buckets: dict[str, list[int]] = defaultdict(list)
    for r in ratings:
        if r.rated_at:
            buckets[r.rated_at.strftime("%Y-%m")].append(r.rating)
    return [
        TimelinePoint(
            period=period,
            count=len(vals),
            avg_rating=round(sum(vals) / len(vals), 2),
        )
        for period, vals in sorted(buckets.items())
    ]


def _percentile(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    k = (len(sorted_vals) - 1) * p
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return float(sorted_vals[int(k)])
    return float(sorted_vals[f] * (c - k) + sorted_vals[c] * (k - f))


def _pearson(xs: list[float], ys: list[float]) -> float | None:
    n = len(xs)
    if n < 3:
        return None
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    dy = math.sqrt(sum((y - my) ** 2 for y in ys))
    if dx == 0 or dy == 0:
        return None
    return num / (dx * dy)


def _skewness(vals: list[float], m: float, sd: float) -> float | None:
    n = len(vals)
    if n < 3 or sd == 0:
        return None
    m3 = sum((x - m) ** 3 for x in vals) / n
    return round(m3 / (sd**3), 3)


def get_deep_analytics(db: Session, year: int | None = None) -> dict:
    """Compute comprehensive statistical analytics & personal trivia from stored ratings."""
    bounds = _year_bounds(year)
    stmt = (
        select(UserRating)
        .join(MediaItem, MediaItem.id == UserRating.media_item_id)
        .options(selectinload(UserRating.media_item).selectinload(MediaItem.genres))
    )
    if bounds:
        stmt = stmt.where(UserRating.rated_at >= bounds[0], UserRating.rated_at < bounds[1])
    rated_rows = db.scalars(stmt).all()

    if not rated_rows:
        return {"empty": True}

    scores = [float(r.rating) for r in rated_rows]
    sorted_scores = sorted(scores)
    n = len(scores)
    mean_val = mean(scores)
    median_val = median(sorted_scores)
    modes = sorted(int(m) for m in multimode(scores))
    q1 = _percentile(sorted_scores, 0.25)
    q3 = _percentile(sorted_scores, 0.75)
    iqr = q3 - q1
    sd_val = stdev(scores) if n >= 2 else 0.0
    var_val = variance(scores) if n >= 2 else 0.0
    skew_val = _skewness(scores, mean_val, sd_val)

    # 1. Distribution with percentages
    counts = Counter(int(r.rating) for r in rated_rows)
    distribution = [
        {
            "rating": i,
            "count": counts.get(i, 0),
            "pct": round(100.0 * counts.get(i, 0) / n, 2),
        }
        for i in range(1, 11)
    ]
    most_freq = max(distribution, key=lambda d: d["count"])
    non_zero = [d for d in distribution if d["count"] > 0]
    least_freq = min(non_zero, key=lambda d: d["count"]) if non_zero else distribution[0]
    high_extreme_count = counts.get(9, 0) + counts.get(10, 0)
    low_extreme_count = counts.get(1, 0) + counts.get(2, 0)
    mid_count = counts.get(5, 0) + counts.get(6, 0) + counts.get(7, 0)

    # 3 & 13 & 15. You vs IMDb + Disagreements
    paired = [r for r in rated_rows if r.media_item and r.media_item.imdb_rating is not None]
    diffs = [r.rating - float(r.media_item.imdb_rating) for r in paired]
    abs_diffs = [abs(d) for d in diffs]
    pearson_imdb = _pearson(
        [float(r.rating) for r in paired],
        [float(r.media_item.imdb_rating) for r in paired],
    )
    disagreements = sum(1 for d in abs_diffs if d >= 2.0)
    within_one = sum(1 for d in abs_diffs if d <= 1.0)

    sorted_by_diff = sorted(paired, key=lambda r: r.rating - float(r.media_item.imdb_rating))
    biggest_loves = [
        {
            "id": r.media_item.id,
            "imdb_id": r.media_item.imdb_id,
            "title": r.media_item.title,
            "release_year": r.media_item.release_year,
            "media_type": r.media_item.media_type,
            "user_rating": r.rating,
            "imdb_rating": r.media_item.imdb_rating,
            "diff": round(r.rating - float(r.media_item.imdb_rating), 2),
        }
        for r in reversed(sorted_by_diff[-5:])
        if (r.rating - float(r.media_item.imdb_rating)) > 0
    ]
    biggest_hates = [
        {
            "id": r.media_item.id,
            "imdb_id": r.media_item.imdb_id,
            "title": r.media_item.title,
            "release_year": r.media_item.release_year,
            "media_type": r.media_item.media_type,
            "user_rating": r.rating,
            "imdb_rating": r.media_item.imdb_rating,
            "diff": round(r.rating - float(r.media_item.imdb_rating), 2),
        }
        for r in sorted_by_diff[:5]
        if (r.rating - float(r.media_item.imdb_rating)) < 0
    ]

    # 4, 5, 6, 16. Evolution & Activity Patterns
    dated = sorted([r for r in rated_rows if r.rated_at is not None], key=lambda r: r.rated_at)
    by_year_map: dict[int, list[int]] = defaultdict(list)
    day_counts: Counter = Counter()
    for r in dated:
        assert r.rated_at is not None
        by_year_map[r.rated_at.year].append(r.rating)
        day_counts[r.rated_at.date()] += 1

    by_year = [
        {
            "year": yr,
            "count": len(vals),
            "pct": round(100.0 * len(vals) / len(dated), 2) if dated else 0.0,
            "avg_rating": round(mean(vals), 2),
            "std_dev": round(stdev(vals), 2) if len(vals) >= 2 else 0.0,
        }
        for yr, vals in sorted(by_year_map.items())
    ]

    q_size = max(1, len(dated) // 4)
    first_25_avg = round(mean(r.rating for r in dated[:q_size]), 2) if dated else None
    last_25_avg = round(mean(r.rating for r in dated[-q_size:]), 2) if dated else None
    evolution_delta = (
        round(last_25_avg - first_25_avg, 2)
        if first_25_avg is not None and last_25_avg is not None
        else None
    )

    unique_days = sorted(day_counts.keys())
    longest_streak = 1 if unique_days else 0
    cur_streak = 1 if unique_days else 0
    longest_gap = 0
    for prev_d, next_d in zip(unique_days, unique_days[1:]):
        delta_days = (next_d - prev_d).days
        if delta_days == 1:
            cur_streak += 1
            longest_streak = max(longest_streak, cur_streak)
        else:
            cur_streak = 1
            longest_gap = max(longest_gap, delta_days - 1)

    busiest_days = [
        {"date": d.isoformat(), "count": c} for d, c in day_counts.most_common(5)
    ]

    # 7 & 8. Decade & Age Analysis
    decade_map: dict[int, list[UserRating]] = defaultdict(list)
    age_rows: list[tuple[float, float, float]] = []
    ref_year = datetime.now().year
    for r in rated_rows:
        yr = r.media_item.release_year if r.media_item else None
        if yr and 1880 <= yr <= ref_year + 2:
            decade = (yr // 10) * 10
            decade_map[decade].append(r)
            if r.media_item.imdb_rating is not None:
                age = float((r.rated_at.year if r.rated_at else ref_year) - yr)
                age_rows.append((age, float(r.rating), float(r.media_item.imdb_rating)))

    by_decade = []
    for dec, items in sorted(decade_map.items()):
        imdbs = [float(i.media_item.imdb_rating) for i in items if i.media_item.imdb_rating is not None]
        by_decade.append(
            {
                "decade": f"{dec}s",
                "decade_num": dec,
                "count": len(items),
                "avg_rating": round(mean(i.rating for i in items), 2),
                "avg_imdb": round(mean(imdbs), 2) if imdbs else None,
            }
        )

    pre_2000 = [r.rating for r in rated_rows if r.media_item.release_year and r.media_item.release_year < 2000]
    post_2000 = [r.rating for r in rated_rows if r.media_item.release_year and r.media_item.release_year >= 2000]

    age_corr = None
    age_partial_corr = None
    if len(age_rows) >= 5:
        ages = [a for a, _, _ in age_rows]
        u_vals = [u for _, u, _ in age_rows]
        i_vals = [im for _, _, im in age_rows]
        r_xy = _pearson(ages, u_vals)
        r_xz = _pearson(ages, i_vals)
        r_yz = _pearson(u_vals, i_vals)
        if r_xy is not None:
            age_corr = round(r_xy, 3)
            if r_xz is not None and r_yz is not None:
                denom = math.sqrt(max(1e-9, (1 - r_xz**2) * (1 - r_yz**2)))
                age_partial_corr = round((r_xy - r_xz * r_yz) / denom, 3)

    # 9 & 10. Genre Rankings & Extremes
    genre_rows_map: dict[str, list[int]] = defaultdict(list)
    for r in rated_rows:
        for g in r.media_item.genres:
            genre_rows_map[g.name].append(r.rating)

    min_genre_samples = 10 if sum(1 for v in genre_rows_map.values() if len(v) >= 10) >= 5 else 2
    base_high_rate = high_extreme_count / n
    base_low_rate = low_extreme_count / n
    ranked_genres = []
    for gname, vals in genre_rows_map.items():
        if len(vals) < min_genre_samples:
            continue
        cnt = len(vals)
        hi_pct = sum(1 for v in vals if v >= 9) / cnt
        lo_pct = sum(1 for v in vals if v <= 2) / cnt
        ranked_genres.append(
            {
                "genre": gname,
                "count": cnt,
                "avg_rating": round(mean(vals), 2),
                "high_extreme_pct": round(100.0 * hi_pct, 1),
                "low_extreme_pct": round(100.0 * lo_pct, 1),
                "high_lift": round((hi_pct - base_high_rate) * 100.0, 1),
                "low_lift": round((lo_pct - base_low_rate) * 100.0, 1),
            }
        )
    fav_genres = sorted(ranked_genres, key=lambda x: x["avg_rating"], reverse=True)[:6]
    least_genres = sorted(ranked_genres, key=lambda x: x["avg_rating"])[:6]
    high_extreme_genres = sorted(ranked_genres, key=lambda x: x["high_lift"], reverse=True)[:4]
    low_extreme_genres = sorted(ranked_genres, key=lambda x: x["low_lift"], reverse=True)[:4]

    # 11. Media-Type Comparison
    mt_map: dict[str, list[UserRating]] = defaultdict(list)
    for r in rated_rows:
        mt_map[r.media_item.media_type].append(r)

    media_types = []
    for mt, items in sorted(mt_map.items(), key=lambda kv: len(kv[1]), reverse=True):
        imdbs = [float(i.media_item.imdb_rating) for i in items if i.media_item.imdb_rating is not None]
        media_types.append(
            {
                "media_type": mt,
                "count": len(items),
                "avg_user_rating": round(mean(i.rating for i in items), 2),
                "avg_imdb_rating": round(mean(imdbs), 2) if imdbs else None,
                "ten_count": sum(1 for i in items if i.rating == 10),
                "one_count": sum(1 for i in items if i.rating == 1),
            }
        )

    # 14. Extreme Clubs (10/10 & 1/10)
    def build_club(score_val: int) -> dict:
        members = [r for r in rated_rows if r.rating == score_val]
        by_mt = dict(Counter(r.media_item.media_type for r in members))
        notable = sorted(
            members,
            key=lambda r: (r.media_item.imdb_vote_count or 0, r.media_item.imdb_rating or 0),
            reverse=True,
        )[:8]
        return {
            "count": len(members),
            "pct": round(100.0 * len(members) / n, 2),
            "by_media_type": by_mt,
            "notable": [
                {
                    "id": r.media_item.id,
                    "imdb_id": r.media_item.imdb_id,
                    "title": r.media_item.title,
                    "release_year": r.media_item.release_year,
                    "media_type": r.media_item.media_type,
                    "imdb_rating": r.media_item.imdb_rating,
                }
                for r in notable
            ],
        }

    ten_club = build_club(10)
    one_club = build_club(1)

    # 12. Director Preferences
    dir_map: dict[str, list[int]] = defaultdict(list)
    dir_coverage = 0
    for r in rated_rows:
        if r.media_item and r.media_item.directors:
            dir_coverage += 1
            for dname in [d.strip() for d in r.media_item.directors.split(",") if d.strip()]:
                dir_map[dname].append(r.rating)

    min_dir_samples = 3 if sum(1 for v in dir_map.values() if len(v) >= 3) >= 5 else 2
    ranked_directors = [
        {
            "director": dname,
            "count": len(vals),
            "avg_rating": round(mean(vals), 2),
            "ten_count": sum(1 for v in vals if v == 10),
            "low_count": sum(1 for v in vals if v <= 3),
        }
        for dname, vals in dir_map.items()
        if len(vals) >= min_dir_samples
    ]
    fav_directors = sorted(ranked_directors, key=lambda x: (x["avg_rating"], x["count"]), reverse=True)[:8]
    disliked_directors = sorted(ranked_directors, key=lambda x: (x["avg_rating"], -x["count"]))[:8]
    most_watched_directors = sorted(ranked_directors, key=lambda x: (x["count"], x["avg_rating"]), reverse=True)[:8]

    # 17. Personal Taste Profile (strictly derived from computed facts)
    profile: list[str] = []
    if diffs:
        avg_d = mean(diffs)
        if avg_d <= -0.4:
            profile.append(f"Harsher than IMDb: you score {abs(avg_d):.2f} points lower than the IMDb average on average.")
        elif avg_d >= 0.4:
            profile.append(f"More generous than IMDb: you score {avg_d:.2f} points higher than the IMDb average.")
        else:
            profile.append(f"Closely aligned with IMDb consensus (average difference {avg_d:+.2f}, r={pearson_imdb:.2f})." if pearson_imdb else "Closely aligned with IMDb consensus.")

    if evolution_delta is not None:
        if evolution_delta <= -0.35:
            profile.append(f"More critical over time: your latest 25% of ratings average {last_25_avg} vs {first_25_avg} in your earliest 25%.")
        elif evolution_delta >= 0.35:
            profile.append(f"More generous over time: your latest 25% of ratings average {last_25_avg} vs {first_25_avg} in your earliest 25%.")
        else:
            profile.append(f"Consistent standards over time (early 25% avg {first_25_avg} vs recent 25% avg {last_25_avg}).")

    if fav_genres:
        top_g = fav_genres[0]
        profile.append(f"Top-rated genre: {top_g['genre']} ({top_g['avg_rating']} avg across {top_g['count']} titles).")
    if least_genres and len(least_genres) > 1:
        bot_g = least_genres[0]
        profile.append(f"Toughest genre: {bot_g['genre']} ({bot_g['avg_rating']} avg across {bot_g['count']} titles).")

    if pre_2000 and post_2000:
        p_avg, n_avg = mean(pre_2000), mean(post_2000)
        if p_avg - n_avg >= 0.3:
            profile.append(f"Classic mirama preference: pre-2000 titles average {p_avg:.2f} vs {n_avg:.2f} for 2000+ releases.")
        elif n_avg - p_avg >= 0.3:
            profile.append(f"Modern release preference: 2000+ titles average {n_avg:.2f} vs {p_avg:.2f} for pre-2000 releases.")

    if longest_streak >= 3:
        profile.append(f"Binge rater: longest streak of {longest_streak} consecutive days with ratings (max {busiest_days[0]['count']} in a single day).")
    if fav_directors:
        profile.append(f"Favorite director: {fav_directors[0]['director']} ({fav_directors[0]['avg_rating']} avg across {fav_directors[0]['count']} titles).")
    if most_watched_directors:
        profile.append(f"Most watched director: {most_watched_directors[0]['director']} ({most_watched_directors[0]['count']} titles, {most_watched_directors[0]['avg_rating']} avg).")

    return {
        "empty": False,
        "stats": {
            "count": n,
            "mean": round(mean_val, 3),
            "median": round(median_val, 2),
            "modes": modes,
            "min": int(min(scores)),
            "max": int(max(scores)),
            "q1": round(q1, 2),
            "q3": round(q3, 2),
            "iqr": round(iqr, 2),
            "std_dev": round(sd_val, 3),
            "variance": round(var_val, 3),
            "skewness": skew_val,
        },
        "distribution": distribution,
        "distribution_summary": {
            "most_frequent": most_freq,
            "least_frequent": least_freq,
            "high_extreme_count": high_extreme_count,
            "high_extreme_pct": round(100.0 * high_extreme_count / n, 2),
            "low_extreme_count": low_extreme_count,
            "low_extreme_pct": round(100.0 * low_extreme_count / n, 2),
            "mid_pct": round(100.0 * mid_count / n, 2),
        },
        "imdb_comparison": {
            "paired_count": len(paired),
            "avg_diff": round(mean(diffs), 3) if diffs else None,
            "mae": round(mean(abs_diffs), 3) if abs_diffs else None,
            "within_one_pct": round(100.0 * within_one / len(paired), 1) if paired else None,
            "disagreement_pct": round(100.0 * disagreements / len(paired), 1) if paired else None,
            "pearson_r": round(pearson_imdb, 3) if pearson_imdb is not None else None,
            "biggest_loves": biggest_loves,
            "biggest_hates": biggest_hates,
        },
        "activity": {
            "dated_count": len(dated),
            "active_days": len(unique_days),
            "avg_per_active_day": round(len(dated) / len(unique_days), 2) if unique_days else 0.0,
            "longest_streak_days": longest_streak,
            "longest_gap_days": longest_gap,
            "busiest_days": busiest_days,
            "by_year": by_year,
            "first_25_avg": first_25_avg,
            "last_25_avg": last_25_avg,
            "evolution_delta": evolution_delta,
        },
        "decades_and_age": {
            "by_decade": by_decade,
            "pre_2000_avg": round(mean(pre_2000), 2) if pre_2000 else None,
            "post_2000_avg": round(mean(post_2000), 2) if post_2000 else None,
            "age_rating_corr": age_corr,
            "age_rating_partial_corr_imdb": age_partial_corr,
        },
        "genres": {
            "min_sample_size": min_genre_samples,
            "favorites": fav_genres,
            "least_favorites": least_genres,
            "high_extreme_genres": high_extreme_genres,
            "low_extreme_genres": low_extreme_genres,
        },
        "media_types": media_types,
        "extreme_clubs": {
            "ten_club": ten_club,
            "one_club": one_club,
        },
        "directors": {
            "available": dir_coverage > 0,
            "coverage_count": dir_coverage,
            "min_sample_size": min_dir_samples,
            "favorites": fav_directors,
            "disliked": disliked_directors,
            "most_watched": most_watched_directors,
        },
        "taste_profile": profile,
    }


def get_available_years(db: Session) -> list[int]:
    dates = db.scalars(select(UserRating.rated_at).where(UserRating.rated_at.is_not(None))).all()
    return sorted({d.year for d in dates if d is not None}, reverse=True)


def get_activity_calendar(db: Session, year: int | None = None) -> dict:
    """Return a 365-day (or full-year) rating activity grid and day-of-week breakdown."""
    bounds = _year_bounds(year)
    stmt = (
        select(UserRating)
        .join(MediaItem, MediaItem.id == UserRating.media_item_id)
        .options(selectinload(UserRating.media_item))
        .where(UserRating.rated_at.is_not(None))
    )
    if bounds:
        stmt = stmt.where(UserRating.rated_at >= bounds[0], UserRating.rated_at < bounds[1])
    rows = db.scalars(stmt).all()

    by_day: dict[date, list[str]] = defaultdict(list)
    dow_ratings: dict[int, list[int]] = defaultdict(list)
    for r in rows:
        if r.rated_at is None:
            continue
        d = r.rated_at.date()
        by_day[d].append(r.media_item.title)
        dow_ratings[d.weekday()].append(r.rating)

    if year is not None:
        start_d = date(year, 1, 1)
        end_d = date(year, 12, 31)
    else:
        end_d = max(by_day.keys()) if by_day else datetime.now(timezone.utc).date()
        start_d = end_d - timedelta(days=364)

    heatmap: list[dict] = []
    cur = start_d
    while cur <= end_d:
        titles = by_day.get(cur, [])
        heatmap.append({"date": cur.isoformat(), "count": len(titles), "titles": titles[:3]})
        cur += timedelta(days=1)

    dow_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    day_of_week = [
        {
            "day": dow_names[i],
            "count": len(dow_ratings[i]),
            "avg_rating": round(mean(dow_ratings[i]), 2) if dow_ratings[i] else None,
        }
        for i in (5, 6, 0, 1, 2, 3, 4)
    ]

    return {
        "start_date": start_d.isoformat(),
        "end_date": end_d.isoformat(),
        "heatmap": heatmap,
        "day_of_week": day_of_week,
    }


def get_watchlist_recommendations(db: Session, limit: int = 8) -> list[dict]:
    """Score unrated watchlist items using personal genre, director, and IMDb rating affinity."""
    rated_rows = db.scalars(
        select(UserRating)
        .join(MediaItem, MediaItem.id == UserRating.media_item_id)
        .options(selectinload(UserRating.media_item).selectinload(MediaItem.genres))
    ).all()
    if not rated_rows:
        return []

    global_avg = mean([r.rating for r in rated_rows])
    genre_sums: dict[str, list[int]] = defaultdict(list)
    dir_sums: dict[str, list[int]] = defaultdict(list)
    for r in rated_rows:
        for g in r.media_item.genres:
            genre_sums[g.name].append(r.rating)
        if r.media_item.directors:
            for d in r.media_item.directors.split(","):
                name = d.strip()
                if name:
                    dir_sums[name].append(r.rating)

    prior_weight = 5
    genre_shrunk = {
        g: (sum(vals) + prior_weight * global_avg) / (len(vals) + prior_weight)
        for g, vals in genre_sums.items()
    }
    dir_avgs = {d: (mean(vals), len(vals)) for d, vals in dir_sums.items() if len(vals) >= 2}

    watchlist_entries = db.scalars(
        select(WatchlistEntry)
        .join(MediaItem, MediaItem.id == WatchlistEntry.media_item_id)
        .outerjoin(UserRating, UserRating.media_item_id == MediaItem.id)
        .where(UserRating.id.is_(None))
        .options(selectinload(WatchlistEntry.media_item).selectinload(MediaItem.genres))
    ).all()

    scored: list[dict] = []
    for entry in watchlist_entries:
        m = entry.media_item
        m_genres = [g.name for g in m.genres]
        if m_genres:
            g_scores = [genre_shrunk.get(g, global_avg) for g in m_genres]
            base_score = mean(g_scores)
        else:
            base_score = global_avg

        dir_boost = 0.0
        best_dir: tuple[str, float] | None = None
        if m.directors:
            for d in m.directors.split(","):
                name = d.strip()
                if name in dir_avgs:
                    d_avg, _ = dir_avgs[name]
                    delta = d_avg - global_avg
                    if best_dir is None or d_avg > best_dir[1]:
                        best_dir = (name, d_avg)
                    dir_boost = max(dir_boost, max(-1.0, min(1.5, delta * 0.45)))

        imdb_boost = (m.imdb_rating - 7.0) * 0.35 if m.imdb_rating is not None else 0.0
        predicted = round(max(1.0, min(10.0, base_score + dir_boost + imdb_boost)), 1)
        match_pct = int(max(50, min(99, round(predicted * 10))))

        reasons: list[str] = []
        if m_genres:
            top_g = max(m_genres, key=lambda g: genre_shrunk.get(g, global_avg))
            if top_g in genre_sums:
                reasons.append(f"{top_g} (your avg {round(mean(genre_sums[top_g]), 1)})")
            else:
                reasons.append(top_g)
        if best_dir is not None:
            reasons.append(f"Dir. {best_dir[0]} (avg {round(best_dir[1], 1)})")
        if m.imdb_rating is not None:
            reasons.append(f"IMDb {m.imdb_rating:.1f}")

        scored.append(
            {
                "id": m.id,
                "imdb_id": m.imdb_id,
                "title": m.title,
                "release_year": m.release_year,
                "media_type": m.media_type,
                "runtime_minutes": m.runtime_minutes,
                "imdb_rating": m.imdb_rating,
                "genres": m_genres[:3],
                "predicted_rating": predicted,
                "match_pct": match_pct,
                "reasons": reasons[:3],
            }
        )

    scored.sort(key=lambda x: (-x["predicted_rating"], -(x["imdb_rating"] or 0.0), x["title"]))
    return scored[:limit]


def get_year_summary(db: Session, year: int) -> dict:
    """Return Year-in-Review highlights (first/last rated, hours, top genres/directors)."""
    bounds = _year_bounds(year)
    assert bounds is not None
    rows = db.scalars(
        select(UserRating)
        .join(MediaItem, MediaItem.id == UserRating.media_item_id)
        .where(UserRating.rated_at >= bounds[0], UserRating.rated_at < bounds[1])
        .options(selectinload(UserRating.media_item).selectinload(MediaItem.genres))
        .order_by(UserRating.rated_at.asc(), UserRating.id.asc())
    ).all()

    if not rows:
        return {"year": year, "empty": True, "total_rated": 0}

    def _brief(r: UserRating) -> dict:
        return {
            "imdb_id": r.media_item.imdb_id,
            "title": r.media_item.title,
            "release_year": r.media_item.release_year,
            "rating": r.rating,
            "rated_at": r.rated_at.date().isoformat() if r.rated_at else None,
        }

    genre_counts: Counter[str] = Counter()
    dir_counts: Counter[str] = Counter()
    total_mins = 0
    for r in rows:
        total_mins += r.media_item.runtime_minutes or 0
        for g in r.media_item.genres:
            genre_counts[g.name] += 1
        if r.media_item.directors:
            for d in r.media_item.directors.split(","):
                name = d.strip()
                if name:
                    dir_counts[name] += 1

    top_rated = sorted(rows, key=lambda r: (-r.rating, -(r.media_item.imdb_rating or 0.0), r.media_item.title))[:3]
    worst_rated = sorted(
        rows,
        key=lambda r: (
            r.rating,
            r.media_item.imdb_rating if r.media_item.imdb_rating is not None else 10.0,
            r.media_item.title,
        ),
    )[:3]

    return {
        "year": year,
        "empty": False,
        "total_rated": len(rows),
        "total_hours": round(total_mins / 60),
        "avg_user_rating": round(mean([r.rating for r in rows]), 2),
        "first_title": _brief(rows[0]),
        "last_title": _brief(rows[-1]),
        "top_rated": [_brief(r) for r in top_rated],
        "worst_rated": [_brief(r) for r in worst_rated],
        "top_genres": [{"name": g, "count": c} for g, c in genre_counts.most_common(5)],
        "top_directors": [{"name": d, "count": c} for d, c in dir_counts.most_common(5)],
    }


def compute_analytics_snapshot(db: Session) -> dict:
    """Compute all analytics payloads and attach UTC computed_at timestamp."""
    computed_at = datetime.now(timezone.utc).isoformat()
    insights = get_deep_analytics(db)
    insights["computed_at"] = computed_at
    return {
        "computed_at": computed_at,
        "overview": get_overview(db).model_dump(),
        "ratings": [b.model_dump() for b in get_rating_distribution(db)],
        "genres": [g.model_dump() for g in get_genre_stats(db)],
        "timeline": [t.model_dump() for t in get_ratings_timeline(db)],
        "insights": insights,
        "activity_calendar": get_activity_calendar(db),
        "watchlist_picks": get_watchlist_recommendations(db),
        "years": get_available_years(db),
        "year_summary": None,
    }


def refresh_analytics_cache(db: Session) -> dict:
    """Recompute analytics and store the snapshot permanently in PostgreSQL."""
    snapshot = compute_analytics_snapshot(db)
    now = datetime.now(timezone.utc)
    row = db.get(AnalyticsSnapshot, 1)
    if row is None:
        row = AnalyticsSnapshot(id=1, payload=snapshot, computed_at=now)
        db.add(row)
    else:
        row.payload = snapshot
        row.computed_at = now
    db.commit()
    return snapshot


def get_cached_analytics(db: Session) -> dict:
    """Return cached analytics from PostgreSQL, computing once if not yet stored."""
    row = db.get(AnalyticsSnapshot, 1)
    if row and row.payload and "activity_calendar" in row.payload and "watchlist_picks" in row.payload:
        return row.payload
    return refresh_analytics_cache(db)


def _compute_year_fingerprint(db: Session, year: int) -> str:
    """Compute a deterministic SHA-256 fingerprint of all rated items in a given year."""
    bounds = _year_bounds(year)
    assert bounds is not None
    rows = db.execute(
        select(
            MediaItem.id,
            UserRating.rating,
            UserRating.rated_at,
            UserRating.updated_at,
            MediaItem.updated_at,
            MediaItem.directors,
            MediaItem.imdb_rating,
        )
        .join(MediaItem, MediaItem.id == UserRating.media_item_id)
        .where(UserRating.rated_at >= bounds[0], UserRating.rated_at < bounds[1])
        .order_by(MediaItem.id.asc())
    ).all()
    h = hashlib.sha256()
    for r in rows:
        h.update(f"{r[0]}|{r[1]}|{r[2]}|{r[3]}|{r[4]}|{r[5]}|{r[6]}\n".encode("utf-8"))
    return h.hexdigest()


def get_dashboard_payload(db: Session, year: int | None = None) -> dict:
    """Return full dashboard analytics, using hash-validated per-year snapshots in PostgreSQL."""
    if year is None:
        return get_cached_analytics(db)

    cached = get_cached_analytics(db)
    fingerprint = _compute_year_fingerprint(db, year)
    row = db.get(AnalyticsSnapshot, year)
    if (
        row
        and row.payload
        and row.payload.get("fingerprint") == fingerprint
        and "year_summary" in row.payload
    ):
        return {
            **row.payload,
            "watchlist_picks": cached.get("watchlist_picks", []),
            "years": cached.get("years") or get_available_years(db),
        }

    now = datetime.now(timezone.utc)
    computed_at = now.isoformat()
    insights = get_deep_analytics(db, year=year)
    insights["computed_at"] = computed_at
    year_payload = {
        "fingerprint": fingerprint,
        "computed_at": computed_at,
        "overview": get_overview(db, year=year).model_dump(),
        "ratings": [b.model_dump() for b in get_rating_distribution(db, year=year)],
        "genres": [g.model_dump() for g in get_genre_stats(db, year=year)],
        "timeline": [t.model_dump() for t in get_ratings_timeline(db, year=year)],
        "insights": insights,
        "activity_calendar": get_activity_calendar(db, year=year),
        "year_summary": get_year_summary(db, year),
    }

    if row is None:
        db.add(AnalyticsSnapshot(id=year, payload=year_payload, computed_at=now))
    else:
        row.payload = year_payload
        row.computed_at = now
    db.commit()

    return {
        **year_payload,
        "watchlist_picks": cached.get("watchlist_picks", []),
        "years": cached.get("years") or get_available_years(db),
    }
