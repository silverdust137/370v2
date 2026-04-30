"""
seed_tmdb.py
============
Cold-start seeder for the MediaHive database.

Sources:
  - TMDB API  (movies + TV series) -> https://developer.themoviedb.org/docs
  - Jikan API (MyAnimeList anime)  -> https://jikan.moe  (no API key needed)

Usage:
  1. pip install requests python-dotenv
  2. Copy backend/.env.example to backend/.env and fill in your DB credentials.
  3. Optional: set TMDB_API_KEY to include movies and TV series.
  4. python database/seed_tmdb.py

Environment variables:
  TMDB_API_KEY=your_tmdb_v3_api_key
  DB_HOST=127.0.0.1
  DB_PORT=3307
  DB_NAME=mediahive
  DB_USER=mediahive_app
  DB_PASSWORD=MediaHiveApp!2026
  MOVIE_PAGES=10
  TV_PAGES=10
  ANIME_PAGES=10
"""

from __future__ import annotations

import logging
import os
import time
import uuid
from datetime import datetime
from pathlib import Path

import pymysql
import requests
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BASE_DIR / "backend" / ".env")
load_dotenv()

# logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

# configuration
TMDB_API_KEY = os.getenv("TMDB_API_KEY", "")
TMDB_BASE_URL = "https://api.themoviedb.org/3"

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "127.0.0.1"),
    "port": int(os.getenv("DB_PORT", "3307")),
    "database": os.getenv("DB_NAME", "mediahive"),
    "user": os.getenv("DB_USER", "mediahive_app"),
    "password": os.getenv("DB_PASSWORD", ""),
    "charset": "utf8mb4",
    "cursorclass": pymysql.cursors.Cursor,
    "autocommit": False,
}

# How many pages to fetch per category (20 items / page for TMDB, 25 for Jikan)
MOVIE_PAGES = int(os.getenv("MOVIE_PAGES", "10"))
TV_PAGES = int(os.getenv("TV_PAGES", "10"))
ANIME_PAGES = int(os.getenv("ANIME_PAGES", "10"))

TMDB_GENRE_MAP: dict[int, str] = {}


def tmdb_get(endpoint: str, params: dict | None = None) -> dict:
    """GET request to TMDB with automatic retry on rate-limit."""
    url = f"{TMDB_BASE_URL}{endpoint}"
    base_params = {"api_key": TMDB_API_KEY, "language": "en-US"}
    if params:
        base_params.update(params)

    for _ in range(3):
        resp = requests.get(url, params=base_params, timeout=10)
        if resp.status_code == 429:
            wait = int(resp.headers.get("Retry-After", 5))
            log.warning("TMDB rate-limit hit, waiting %ds", wait)
            time.sleep(wait)
            continue
        resp.raise_for_status()
        return resp.json()

    raise RuntimeError(f"TMDB request failed after retries: {endpoint}")


def jikan_get(endpoint: str, params: dict | None = None) -> dict:
    """GET request to Jikan (MAL) with polite rate-limiting."""
    url = f"https://api.jikan.moe/v4{endpoint}"
    for _ in range(3):
        resp = requests.get(url, params=params, timeout=10)
        if resp.status_code == 429:
            log.warning("Jikan rate-limit hit, waiting 2s")
            time.sleep(2)
            continue
        resp.raise_for_status()
        time.sleep(0.4)
        return resp.json()

    raise RuntimeError(f"Jikan request failed after retries: {endpoint}")


def parse_date(date_str: str | None) -> str | None:
    if not date_str:
        return None
    try:
        return datetime.strptime(date_str[:10], "%Y-%m-%d").strftime("%Y-%m-%d")
    except ValueError:
        return None


class DB:
    def __init__(self):
        self.conn = pymysql.connect(**DB_CONFIG)
        self.cur = self.conn.cursor()

    def commit(self):
        self.conn.commit()

    def close(self):
        self.cur.close()
        self.conn.close()

    def upsert_media_content(
        self,
        media_id: str,
        title: str,
        release_date: str | None,
        synopsis: str | None,
        poster_url: str | None = None,
    ) -> None:
        self.cur.execute(
            """
            INSERT INTO Media_Content (media_id, title, release_date, synopsis, poster_url)
            VALUES (%s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                title        = VALUES(title),
                release_date = VALUES(release_date),
                synopsis     = VALUES(synopsis),
                poster_url   = VALUES(poster_url)
            """,
            (media_id, title, release_date, synopsis, poster_url),
        )

    def upsert_movie(
        self,
        media_id: str,
        runtime: int | None,
        box_office: float | None,
    ) -> None:
        self.cur.execute(
            """
            INSERT INTO Movie (media_id, runtime, box_office)
            VALUES (%s, %s, %s)
            ON DUPLICATE KEY UPDATE
                runtime    = VALUES(runtime),
                box_office = VALUES(box_office)
            """,
            (media_id, runtime, box_office),
        )

    def upsert_tv_series(
        self,
        media_id: str,
        total_seasons: int | None,
        status: str | None,
    ) -> None:
        self.cur.execute(
            """
            INSERT INTO TV_Series (media_id, total_seasons, status)
            VALUES (%s, %s, %s)
            ON DUPLICATE KEY UPDATE
                total_seasons = VALUES(total_seasons),
                status        = VALUES(status)
            """,
            (media_id, total_seasons, status),
        )

    def upsert_anime(
        self,
        media_id: str,
        source_material: str | None,
        total_episodes: int | None,
    ) -> None:
        self.cur.execute(
            """
            INSERT INTO Anime (media_id, source_material, total_episodes)
            VALUES (%s, %s, %s)
            ON DUPLICATE KEY UPDATE
                source_material = VALUES(source_material),
                total_episodes  = VALUES(total_episodes)
            """,
            (media_id, source_material, total_episodes),
        )

    def insert_genres(self, media_id: str, genres: list[str]) -> None:
        for genre in genres:
            self.cur.execute(
                """
                INSERT IGNORE INTO Genre (media_id, type)
                VALUES (%s, %s)
                """,
                (media_id, genre),
            )


def load_tmdb_genres() -> None:
    log.info("Loading TMDB genre list...")
    for media_type in ("movie", "tv"):
        data = tmdb_get(f"/genre/{media_type}/list")
        for genre in data.get("genres", []):
            TMDB_GENRE_MAP[genre["id"]] = genre["name"]
    log.info("Loaded %d TMDB genres", len(TMDB_GENRE_MAP))


def seed_movies(db: DB) -> None:
    log.info("=== Seeding MOVIES ===")
    total = 0

    for page in range(1, MOVIE_PAGES + 1):
        data = tmdb_get("/movie/popular", {"page": page})
        results = data.get("results", [])
        log.info("  Page %d/%d - %d items", page, MOVIE_PAGES, len(results))

        for item in results:
            tmdb_id = item["id"]
            media_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"tmdb:movie:{tmdb_id}"))

            try:
                detail = tmdb_get(f"/movie/{tmdb_id}")
            except Exception as exc:
                log.warning("    Skipping movie %s: %s", tmdb_id, exc)
                continue

            title = detail.get("title") or item.get("title", "Unknown")
            release_date = parse_date(detail.get("release_date"))
            synopsis = detail.get("overview") or None
            runtime = detail.get("runtime") or None
            box_office = detail.get("revenue") or None
            poster_path = detail.get("poster_path") or item.get("poster_path")
            poster_url = f"https://image.tmdb.org/t/p/w500{poster_path}" if poster_path else None
            genre_names = [
                TMDB_GENRE_MAP.get(genre["id"], genre["name"])
                for genre in detail.get("genres", [])
            ]

            db.upsert_media_content(media_id, title, release_date, synopsis, poster_url)
            db.upsert_movie(media_id, runtime, box_office if box_office else None)
            db.insert_genres(media_id, genre_names)
            total += 1

        db.commit()
        time.sleep(0.25)

    log.info("Movies seeded: %d", total)


def seed_tv_series(db: DB) -> None:
    log.info("=== Seeding TV SERIES ===")
    total = 0

    for page in range(1, TV_PAGES + 1):
        data = tmdb_get("/tv/popular", {"page": page})
        results = data.get("results", [])
        log.info("  Page %d/%d - %d items", page, TV_PAGES, len(results))

        for item in results:
            tmdb_id = item["id"]
            media_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"tmdb:tv:{tmdb_id}"))

            try:
                detail = tmdb_get(f"/tv/{tmdb_id}")
            except Exception as exc:
                log.warning("    Skipping TV %s: %s", tmdb_id, exc)
                continue

            title = detail.get("name") or item.get("name", "Unknown")
            release_date = parse_date(detail.get("first_air_date"))
            synopsis = detail.get("overview") or None
            total_seasons = detail.get("number_of_seasons") or None
            status = detail.get("status") or None
            poster_path = detail.get("poster_path") or item.get("poster_path")
            poster_url = f"https://image.tmdb.org/t/p/w500{poster_path}" if poster_path else None
            genre_names = [
                TMDB_GENRE_MAP.get(genre["id"], genre["name"])
                for genre in detail.get("genres", [])
            ]

            db.upsert_media_content(media_id, title, release_date, synopsis, poster_url)
            db.upsert_tv_series(media_id, total_seasons, status)
            db.insert_genres(media_id, genre_names)
            total += 1

        db.commit()
        time.sleep(0.25)

    log.info("TV series seeded: %d", total)


SOURCE_MAP = {
    "manga": "Manga",
    "light_novel": "Light Novel",
    "visual_novel": "Visual Novel",
    "game": "Game",
    "original": "Original",
    "novel": "Novel",
    "other": "Other",
}


def seed_anime(db: DB) -> None:
    log.info("=== Seeding ANIME (Jikan) ===")
    total = 0

    for page in range(1, ANIME_PAGES + 1):
        data = jikan_get("/top/anime", {"page": page, "limit": 25})
        results = data.get("data", [])
        log.info("  Page %d/%d - %d items", page, ANIME_PAGES, len(results))

        for item in results:
            mal_id = item["mal_id"]
            media_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"mal:anime:{mal_id}"))

            title = item.get("title_english") or item.get("title", "Unknown")
            release_date = parse_date(item.get("aired", {}).get("from"))
            synopsis = item.get("synopsis") or None
            total_episodes = item.get("episodes") or None
            source_raw = (item.get("source") or "").lower()
            source_material = SOURCE_MAP.get(source_raw, source_raw.capitalize() or None)
            poster_url = (
                item.get("images", {}).get("jpg", {}).get("large_image_url")
                or item.get("images", {}).get("jpg", {}).get("image_url")
            )
            genres = [genre["name"] for genre in item.get("genres", [])]
            genres += [genre["name"] for genre in item.get("themes", [])]

            db.upsert_media_content(media_id, title, release_date, synopsis, poster_url)
            db.upsert_anime(media_id, source_material, total_episodes)
            db.insert_genres(media_id, genres)
            total += 1

        db.commit()

    log.info("Anime seeded: %d", total)


def main() -> None:
    log.info("Connecting to MySQL at %s:%s...", DB_CONFIG["host"], DB_CONFIG["port"])
    db = DB()

    try:
        if TMDB_API_KEY:
            try:
                load_tmdb_genres()
                seed_movies(db)
                seed_tv_series(db)
            except Exception as exc:
                log.warning("TMDB seeding failed, skipping movies and TV series: %s", exc)
        else:
            log.warning("TMDB_API_KEY is not set, skipping movies and TV series.")

        seed_anime(db)
        log.info("Cold-start seeding complete.")
    except Exception:
        log.exception("Seeding failed, rolling back")
        db.conn.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
