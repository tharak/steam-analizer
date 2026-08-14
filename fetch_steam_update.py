"""
Reproduces the steam-insights dataset's collection methodology so the
catalog can be extended with games released after the original October
2024 snapshot.

Inferred pipeline (the source repo ships no scraper, only the exported
CSVs — this is reverse-engineered from the table schemas):

  1. Candidate app ids come from the Steam store search endpoint
     (sort_by=Released_DESC) for anything not already present locally.
  2. Per app id:
       - store.steampowered.com/api/appdetails      -> games, genres,
         categories, descriptions, promotional, part of reviews
         (metacritic, recommendations)
       - store.steampowered.com/appreviews/<id>     -> review_score,
         review_score_description, positive/negative/total
       - steamspy.com/api.php?request=appdetails    -> steamspy_insights,
         tags, steamspy_* review fields

  3. Rows are written with the same CSV dialect as the original files:
     every field quoted, backslash-escaped inner quotes (QUOTE_ALL,
     escapechar='\\', doublequote=False) — this is what makes the
     original CSVs need special parsing (see analyze.py).

Rate limits are conservative and unofficial (Steam does not document
them): ~1 request/1.5s to store.steampowered.com, ~1 request/1s to
steamspy.com. Fetching the full ~140k-game catalog at this pace is a
multi-day job; this script is meant to be run against a bounded batch
(new releases, a watchlist, etc).
"""
import csv
import json
import os
import sys
import time
import urllib.request
import urllib.error
from datetime import datetime

STORE_DELAY = 1.5
SPY_DELAY = 1.1
UA = "Mozilla/5.0 (X11; Linux x86_64) SteamInsightsUpdateBot/1.0 (contact: research use)"


def http_json(url, retries=3):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.load(r)
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError) as e:
            if attempt == retries - 1:
                print(f"  ! giving up on {url}: {e}", file=sys.stderr)
                return None
            time.sleep(2 * (attempt + 1))


def fetch_appdetails(appid):
    data = http_json(f"https://store.steampowered.com/api/appdetails?appids={appid}&cc=us&l=en")
    if not data:
        return None
    entry = data.get(str(appid))
    if not entry or not entry.get("success"):
        return None
    return entry.get("data")


def fetch_reviews_summary(appid):
    data = http_json(
        f"https://store.steampowered.com/appreviews/{appid}?json=1&language=all&purchase_type=all&num_per_page=0"
    )
    if not data or data.get("success") != 1:
        return None
    return data.get("query_summary", {})


def fetch_steamspy(appid):
    return http_json(f"https://steamspy.com/api.php?request=appdetails&appid={appid}")


def na(v):
    return r"\N" if v is None or v == "" else v


def iso_date(raw):
    """Normalize Steam's human-readable release date to the original
    dataset's YYYY-MM-DD convention. Falls back to the raw string
    (e.g. 'Coming soon') if it doesn't parse."""
    if not raw:
        return ""
    for fmt in ("%b %d, %Y", "%d %b, %Y"):
        try:
            return datetime.strptime(raw, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return raw


def collect_one(appid):
    d = fetch_appdetails(appid)
    time.sleep(STORE_DELAY)
    if d is None:
        return None
    rv = fetch_reviews_summary(appid)
    time.sleep(STORE_DELAY)
    spy = fetch_steamspy(appid)
    time.sleep(SPY_DELAY)

    row = {"app_id": appid, "detail": d, "reviews": rv or {}, "spy": spy or {}}
    return row


def build_tables(rows):
    games, genres, tags, cats, reviews, spy_rows, descriptions, promotional = ([] for _ in range(8))

    for r in rows:
        appid = r["app_id"]
        d = r["detail"]
        rv = r["reviews"]
        spy = r["spy"]

        games.append({
            "app_id": appid,
            "name": d.get("name", ""),
            "release_date": iso_date(d.get("release_date", {}).get("date", "")),
            "is_free": int(bool(d.get("is_free"))),
            "price_overview": json.dumps(d["price_overview"]) if d.get("price_overview") else r"\N",
            "languages": d.get("supported_languages", ""),
            "type": d.get("type", "game"),
        })

        for g in d.get("genres", []):
            genres.append({"app_id": appid, "genre": g.get("description")})

        for c in d.get("categories", []):
            cats.append({"app_id": appid, "category": c.get("description")})

        descriptions.append({
            "app_id": appid,
            "summary": d.get("short_description", ""),
            "extensive": d.get("detailed_description", ""),
            "about": d.get("about_the_game", ""),
        })

        screenshots = [
            {"id": s.get("id"), "path_full": s.get("path_full"), "path_thumbnail": s.get("path_thumbnail")}
            for s in d.get("screenshots", [])
        ]
        promotional.append({
            "app_id": appid,
            "header_image": d.get("header_image", ""),
            "background_image": d.get("background_raw", d.get("background", "")),
            "screenshots": json.dumps(screenshots) if screenshots else r"\N",
            "movies": json.dumps(d.get("movies")) if d.get("movies") else r"\N",
        })

        meta = d.get("metacritic") or {}
        rec = d.get("recommendations") or {}
        reviews.append({
            "app_id": appid,
            "review_score": r"\N",
            "review_score_description": rv.get("review_score_desc", r"\N"),
            "positive": rv.get("total_positive", r"\N"),
            "negative": rv.get("total_negative", r"\N"),
            "total": rv.get("total_reviews", r"\N"),
            "metacritic_score": meta.get("score", r"\N"),
            "reviews": r"\N",
            "recommendations": rec.get("total", r"\N"),
            "steamspy_user_score": spy.get("userscore", r"\N") if spy else r"\N",
            "steamspy_score_rank": na(spy.get("score_rank")) if spy else r"\N",
            "steamspy_positive": spy.get("positive", r"\N") if spy else r"\N",
            "steamspy_negative": spy.get("negative", r"\N") if spy else r"\N",
        })

        if spy:
            for t in (spy.get("tags") or {}).keys():
                tags.append({"app_id": appid, "tag": t})
            spy_rows.append({
                "app_id": appid,
                "developer": spy.get("developer", r"\N"),
                "publisher": spy.get("publisher", r"\N"),
                "owners_range": spy.get("owners", r"\N"),
                "concurrent_users_yesterday": spy.get("ccu", r"\N"),
                "playtime_average_forever": spy.get("average_forever", r"\N"),
                "playtime_average_2weeks": spy.get("average_2weeks", r"\N"),
                "playtime_median_forever": spy.get("median_forever", r"\N"),
                "playtime_median_2weeks": spy.get("median_2weeks", r"\N"),
                "price": spy.get("price", r"\N"),
                "initial_price": spy.get("initialprice", r"\N"),
                "discount": spy.get("discount", r"\N"),
                "languages": spy.get("languages", r"\N"),
                "genres": spy.get("genre", r"\N"),
            })

    return {
        "games": games, "genres": genres, "tags": tags, "categories": cats,
        "reviews": reviews, "steamspy_insights": spy_rows,
        "descriptions": descriptions, "promotional": promotional,
    }


def write_csv(path, rows, fieldnames):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, quoting=csv.QUOTE_ALL, escapechar="\\", doublequote=False)
        w.writeheader()
        for row in rows:
            w.writerow(row)


SCHEMAS = {
    "games": ["app_id", "name", "release_date", "is_free", "price_overview", "languages", "type"],
    "genres": ["app_id", "genre"],
    "tags": ["app_id", "tag"],
    "categories": ["app_id", "category"],
    "reviews": ["app_id", "review_score", "review_score_description", "positive", "negative", "total",
                "metacritic_score", "reviews", "recommendations", "steamspy_user_score",
                "steamspy_score_rank", "steamspy_positive", "steamspy_negative"],
    "steamspy_insights": ["app_id", "developer", "publisher", "owners_range", "concurrent_users_yesterday",
                           "playtime_average_forever", "playtime_average_2weeks", "playtime_median_forever",
                           "playtime_median_2weeks", "price", "initial_price", "discount", "languages", "genres"],
    "descriptions": ["app_id", "summary", "extensive", "about"],
    "promotional": ["app_id", "header_image", "background_image", "screenshots", "movies"],
}


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("appid_json", help="JSON file: list of [appid, name] pairs, or list of appids")
    ap.add_argument("out_dir")
    args = ap.parse_args()

    candidates = json.load(open(args.appid_json))
    appids = [c[0] if isinstance(c, list) else c for c in candidates]

    os.makedirs(args.out_dir, exist_ok=True)
    rows = []
    for i, appid in enumerate(appids, 1):
        print(f"[{i}/{len(appids)}] fetching {appid}...", flush=True)
        row = collect_one(appid)
        if row is None:
            print(f"  skipped {appid} (no store data / delisted / not a real app)")
            continue
        rows.append(row)

    tables = build_tables(rows)
    for name, data in tables.items():
        write_csv(os.path.join(args.out_dir, f"{name}.csv"), data, SCHEMAS[name])
        print(f"wrote {len(data)} rows -> {name}.csv")


if __name__ == "__main__":
    main()
