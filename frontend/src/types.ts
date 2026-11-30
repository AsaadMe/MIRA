export interface MediaItemSummary {
  id: number;
  imdb_id: string;
  title: string;
  release_year: number | null;
  media_type: string;
  runtime_minutes: number | null;
  imdb_rating: number | null;
  poster_url: string | null;
  genres: string[];
  user_rating: number | null;
  rated_at: string | null;
  in_watchlist: boolean;
  watchlist_added_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface LibraryCounts {
  all: number;
  movies: number;
  tv_series: number;
  video_game: number;
  rated: number;
  watchlist: number;
}

export interface MediaItemDetail extends MediaItemSummary {
  original_title: string | null;
  release_date: string | null;
  imdb_vote_count: number | null;
  plot: string | null;
  directors?: string[];
  metadata_updated_at: string | null;
}

export interface PaginatedMediaItems {
  items: MediaItemSummary[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface JobOut {
  id: string;
  rq_job_id: string | null;
  job_type: string;
  status: "queued" | "started" | "completed" | "failed";
  progress: Record<string, number> | null;
  result_summary: Record<string, unknown> | null;
  error_message: string | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
}

export interface SyncHistoryOut {
  id: number;
  sync_type: string;
  status: string;
  started_at: string;
  completed_at: string | null;
  items_found: number;
  items_added: number;
  items_updated: number;
  items_removed: number;
  error_message: string | null;
}

export interface AppSettings {
  imdb_user_id: string | null;
  imdb_profile_url: string | null;
  auto_sync_enabled: boolean;
  sync_interval_hours: number;
  last_successful_sync_at: string | null;
}

export interface AnalyticsOverview {
  total_titles: number;
  total_rated: number;
  total_watchlist: number;
  total_movies: number;
  total_series: number;
  total_games: number;
  avg_user_rating: number | null;
  avg_imdb_rating: number | null;
  total_runtime_minutes: number;
}

export interface RatingBucket {
  rating: number;
  count: number;
}

export interface GenreStat {
  genre: string;
  count: number;
  avg_user_rating: number | null;
}

export interface TimelinePoint {
  period: string;
  count: number;
  avg_rating: number | null;
}

export interface IMDbSearchResult {
  imdb_id: string;
  title: string;
  release_year: number | null;
  media_type: string;
  poster_url: string | null;
  cast: string | null;
}

export interface DisagreementItem {
  id: number;
  imdb_id: string;
  title: string;
  release_year: number | null;
  media_type: string;
  user_rating: number;
  imdb_rating: number;
  diff: number;
}

export interface ClubEntry {
  id: number;
  imdb_id: string;
  title: string;
  release_year: number | null;
  media_type: string;
  imdb_rating: number | null;
}

export interface AnalyticsInsights {
  empty: boolean;
  computed_at?: string;
  stats?: {
    count: number;
    mean: number;
    median: number;
    modes: number[];
    min: number;
    max: number;
    q1: number;
    q3: number;
    iqr: number;
    std_dev: number;
    variance: number;
    skewness: number | null;
  };
  distribution?: { rating: number; count: number; pct: number }[];
  distribution_summary?: {
    most_frequent: { rating: number; count: number; pct: number };
    least_frequent: { rating: number; count: number; pct: number };
    high_extreme_count: number;
    high_extreme_pct: number;
    low_extreme_count: number;
    low_extreme_pct: number;
    mid_pct: number;
  };
  imdb_comparison?: {
    paired_count: number;
    avg_diff: number | null;
    mae: number | null;
    within_one_pct: number | null;
    disagreement_pct: number | null;
    pearson_r: number | null;
    biggest_loves: DisagreementItem[];
    biggest_hates: DisagreementItem[];
  };
  activity?: {
    dated_count: number;
    active_days: number;
    avg_per_active_day: number;
    longest_streak_days: number;
    longest_gap_days: number;
    busiest_days: { date: string; count: number }[];
    by_year: { year: number; count: number; pct: number; avg_rating: number; std_dev: number }[];
    first_25_avg: number | null;
    last_25_avg: number | null;
    evolution_delta: number | null;
  };
  decades_and_age?: {
    by_decade: { decade: string; decade_num: number; count: number; avg_rating: number; avg_imdb: number | null }[];
    pre_2000_avg: number | null;
    post_2000_avg: number | null;
    age_rating_corr: number | null;
    age_rating_partial_corr_imdb: number | null;
  };
  genres?: {
    min_sample_size: number;
    favorites: { genre: string; count: number; avg_rating: number; high_extreme_pct: number; low_extreme_pct: number; high_lift: number; low_lift: number }[];
    least_favorites: { genre: string; count: number; avg_rating: number; high_extreme_pct: number; low_extreme_pct: number; high_lift: number; low_lift: number }[];
    high_extreme_genres: { genre: string; count: number; high_extreme_pct: number; high_lift: number }[];
    low_extreme_genres: { genre: string; count: number; low_extreme_pct: number; low_lift: number }[];
  };
  media_types?: {
    media_type: string;
    count: number;
    avg_user_rating: number;
    avg_imdb_rating: number | null;
    ten_count: number;
    one_count: number;
  }[];
  extreme_clubs?: {
    ten_club: { count: number; pct: number; by_media_type: Record<string, number>; notable: ClubEntry[] };
    one_club: { count: number; pct: number; by_media_type: Record<string, number>; notable: ClubEntry[] };
  };
  directors?: {
    available: boolean;
    coverage_count?: number;
    min_sample_size?: number;
    favorites?: { director: string; count: number; avg_rating: number; ten_count: number; low_count: number }[];
    disliked?: { director: string; count: number; avg_rating: number; ten_count: number; low_count: number }[];
    most_watched?: { director: string; count: number; avg_rating: number; ten_count: number; low_count: number }[];
  };
  taste_profile?: string[];
}

export interface ActivityHeatmapDay {
  date: string;
  count: number;
  titles: string[];
}

export interface DayOfWeekStat {
  day: string;
  count: number;
  avg_rating: number | null;
}

export interface ActivityCalendar {
  start_date: string;
  end_date: string;
  heatmap: ActivityHeatmapDay[];
  day_of_week: DayOfWeekStat[];
}

export interface WatchlistPick {
  id: number;
  imdb_id: string;
  title: string;
  release_year: number | null;
  media_type: string;
  runtime_minutes: number | null;
  imdb_rating: number | null;
  genres: string[];
  predicted_rating: number;
  match_pct: number;
  reasons: string[];
}

export interface YearTitleBrief {
  imdb_id: string;
  title: string;
  release_year: number | null;
  rating: number;
  rated_at: string | null;
}

export interface YearSummary {
  year: number;
  empty: boolean;
  total_rated: number;
  total_hours?: number;
  avg_user_rating?: number;
  first_title?: YearTitleBrief;
  last_title?: YearTitleBrief;
  top_rated?: YearTitleBrief[];
  worst_rated?: YearTitleBrief[];
  top_genres?: { name: string; count: number }[];
  top_directors?: { name: string; count: number }[];
}

export interface DashboardPayload {
  computed_at: string;
  overview: AnalyticsOverview;
  ratings: RatingBucket[];
  genres: GenreStat[];
  timeline: TimelinePoint[];
  insights: AnalyticsInsights;
  activity_calendar?: ActivityCalendar;
  watchlist_picks?: WatchlistPick[];
  years?: number[];
  year_summary?: YearSummary | null;
}
