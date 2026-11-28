from collections import Counter, defaultdict
from datetime import datetime, timezone
import logging
import math
from statistics import mean, median, multimode, stdev, variance

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models import AnalyticsSnapshot, Genre, Movie, MovieGenre, UserRating, WatchlistEntry
from app.schemas import AnalyticsOverview, GenreStat, RatingBucket, TimelinePoint

logger = logging.getLogger(__name__)


def get_overview(db: Session) -> AnalyticsOverview:
    total_rated = db.scalar(select(func.count(UserRating.id))) or 0
    total_watchlist = db.scalar(select(func.count(WatchlistEntry.id))) or 0
    rated_by_type = dict(
        db.execute(
            select(Movie.media_type, func.count(Movie.id))
            .join(UserRating, UserRating.movie_id == Movie.id)
            .where(Movie.media_type.in_(["movie", "tv_series", "video_game"]))
            .group_by(Movie.media_type)
        ).all()
    )
    total_movies = rated_by_type.get("movie", 0)
    total_series = rated_by_type.get("tv_series", 0)
    total_games = rated_by_type.get("video_game", 0)
    avg_user = db.scalar(select(func.avg(UserRating.rating)))
    avg_imdb = db.scalar(
        select(func.avg(Movie.imdb_rating))
        .join(UserRating, UserRating.movie_id == Movie.id)
        .where(Movie.imdb_rating.is_not(None))
    )
    total_runtime = (
        db.scalar(
            select(func.coalesce(func.sum(Movie.runtime_minutes), 0)).join(
                UserRating, UserRating.movie_id == Movie.id
            )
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


def get_rating_distribution(db: Session) -> list[RatingBucket]:
    rows = db.execute(
        select(UserRating.rating, func.count(UserRating.id)).group_by(UserRating.rating)
    ).all()
    counts = {r: c for r, c in rows}
    return [RatingBucket(rating=i, count=counts.get(i, 0)) for i in range(1, 11)]


def get_genre_stats(db: Session, limit: int = 12) -> list[GenreStat]:
    rows = db.execute(
        select(
            Genre.name,
            func.count(MovieGenre.movie_id),
            func.avg(UserRating.rating),
        )
        .join(MovieGenre, MovieGenre.genre_id == Genre.id)
        .join(UserRating, UserRating.movie_id == MovieGenre.movie_id)
        .group_by(Genre.name)
        .order_by(func.count(MovieGenre.movie_id).desc())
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


def get_ratings_timeline(db: Session) -> list[TimelinePoint]:
    ratings = db.scalars(
        select(UserRating).where(UserRating.rated_at.is_not(None)).order_by(UserRating.rated_at.asc())
    ).all()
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


def get_deep_analytics(db: Session) -> dict:
    """Compute comprehensive statistical analytics & personal trivia from stored ratings."""
    rated_rows = db.scalars(
        select(UserRating)
        .join(Movie, Movie.id == UserRating.movie_id)
        .options(selectinload(UserRating.movie).selectinload(Movie.genres))
    ).all()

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
    paired = [r for r in rated_rows if r.movie and r.movie.imdb_rating is not None]
    diffs = [r.rating - float(r.movie.imdb_rating) for r in paired]
    abs_diffs = [abs(d) for d in diffs]
    pearson_imdb = _pearson(
        [float(r.rating) for r in paired],
        [float(r.movie.imdb_rating) for r in paired],
    )
    disagreements = sum(1 for d in abs_diffs if d >= 2.0)
    within_one = sum(1 for d in abs_diffs if d <= 1.0)

    sorted_by_diff = sorted(paired, key=lambda r: r.rating - float(r.movie.imdb_rating))
    biggest_loves = [
        {
            "id": r.movie.id,
            "imdb_id": r.movie.imdb_id,
            "title": r.movie.title,
            "release_year": r.movie.release_year,
            "media_type": r.movie.media_type,
            "user_rating": r.rating,
            "imdb_rating": r.movie.imdb_rating,
            "diff": round(r.rating - float(r.movie.imdb_rating), 2),
        }
        for r in reversed(sorted_by_diff[-5:])
        if (r.rating - float(r.movie.imdb_rating)) > 0
    ]
    biggest_hates = [
        {
            "id": r.movie.id,
            "imdb_id": r.movie.imdb_id,
            "title": r.movie.title,
            "release_year": r.movie.release_year,
            "media_type": r.movie.media_type,
            "user_rating": r.rating,
            "imdb_rating": r.movie.imdb_rating,
            "diff": round(r.rating - float(r.movie.imdb_rating), 2),
        }
        for r in sorted_by_diff[:5]
        if (r.rating - float(r.movie.imdb_rating)) < 0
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
        yr = r.movie.release_year if r.movie else None
        if yr and 1880 <= yr <= ref_year + 2:
            decade = (yr // 10) * 10
            decade_map[decade].append(r)
            if r.movie.imdb_rating is not None:
                age = float((r.rated_at.year if r.rated_at else ref_year) - yr)
                age_rows.append((age, float(r.rating), float(r.movie.imdb_rating)))

    by_decade = []
    for dec, items in sorted(decade_map.items()):
        imdbs = [float(i.movie.imdb_rating) for i in items if i.movie.imdb_rating is not None]
        by_decade.append(
            {
                "decade": f"{dec}s",
                "decade_num": dec,
                "count": len(items),
                "avg_rating": round(mean(i.rating for i in items), 2),
                "avg_imdb": round(mean(imdbs), 2) if imdbs else None,
            }
        )

    pre_2000 = [r.rating for r in rated_rows if r.movie.release_year and r.movie.release_year < 2000]
    post_2000 = [r.rating for r in rated_rows if r.movie.release_year and r.movie.release_year >= 2000]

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
        for g in r.movie.genres:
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
        mt_map[r.movie.media_type].append(r)

    media_types = []
    for mt, items in sorted(mt_map.items(), key=lambda kv: len(kv[1]), reverse=True):
        imdbs = [float(i.movie.imdb_rating) for i in items if i.movie.imdb_rating is not None]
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
        by_mt = dict(Counter(r.movie.media_type for r in members))
        notable = sorted(
            members,
            key=lambda r: (r.movie.imdb_vote_count or 0, r.movie.imdb_rating or 0),
            reverse=True,
        )[:8]
        return {
            "count": len(members),
            "pct": round(100.0 * len(members) / n, 2),
            "by_media_type": by_mt,
            "notable": [
                {
                    "id": r.movie.id,
                    "imdb_id": r.movie.imdb_id,
                    "title": r.movie.title,
                    "release_year": r.movie.release_year,
                    "media_type": r.movie.media_type,
                    "imdb_rating": r.movie.imdb_rating,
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
        if r.movie and r.movie.directors:
            dir_coverage += 1
            for dname in [d.strip() for d in r.movie.directors.split(",") if d.strip()]:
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
    if row and row.payload:
        return row.payload
    return refresh_analytics_cache(db)
