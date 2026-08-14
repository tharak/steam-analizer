import pandas as pd
import numpy as np
import json
import re

pd.set_option('display.width', 200)

BASE = "data"

# ---------- Load ----------
CSV_OPTS = dict(escapechar="\\", doublequote=False)

games = pd.read_csv(f"{BASE}/games/games.csv", usecols=["app_id","name","release_date","is_free","type"],
                     dtype={"app_id":"int64","is_free":"str","type":"str"}, low_memory=False, **CSV_OPTS)
games = games[games["type"]=="game"].copy()
games["release_date"] = pd.to_datetime(games["release_date"], errors="coerce", format="mixed")
games["release_year"] = games["release_date"].dt.year

genres = pd.read_csv(f"{BASE}/genres/genres.csv", dtype={"app_id":"int64","genre":"str"}, **CSV_OPTS)
tags = pd.read_csv(f"{BASE}/tags/tags.csv", dtype={"app_id":"int64","tag":"str"}, **CSV_OPTS)
cats = pd.read_csv(f"{BASE}/categories/categories.csv", dtype={"app_id":"int64","category":"str"}, **CSV_OPTS)

reviews = pd.read_csv(f"{BASE}/reviews/reviews.csv",
                       usecols=["app_id","review_score","positive","negative","total","metacritic_score"],
                       dtype={"app_id":"int64"}, na_values="\\N", **CSV_OPTS)

spy = pd.read_csv(f"{BASE}/steamspy_insights/steamspy_insights.csv",
                   usecols=["app_id","owners_range","playtime_average_forever","playtime_median_forever","price","initial_price"],
                   dtype={"app_id":"int64"}, na_values="\\N", **CSV_OPTS)

# owners_range midpoint
def owners_mid(s):
    if pd.isna(s): return np.nan
    m = re.findall(r"[\d,]+", str(s))
    if len(m) < 2: return np.nan
    lo = int(m[0].replace(",",""))
    hi = int(m[1].replace(",",""))
    return (lo+hi)/2

spy["owners_mid"] = spy["owners_range"].apply(owners_mid)
spy["price"] = pd.to_numeric(spy["price"], errors="coerce")
spy["price_usd"] = spy["price"] / 100.0
spy["playtime_average_forever"] = pd.to_numeric(spy["playtime_average_forever"], errors="coerce")
spy["playtime_median_forever"] = pd.to_numeric(spy["playtime_median_forever"], errors="coerce")

for c in ["review_score","positive","negative","total","metacritic_score"]:
    reviews[c] = pd.to_numeric(reviews[c], errors="coerce")

print("games (type=game):", len(games))
print("release_year range:", games["release_year"].min(), "-", games["release_year"].max())

# ---------- Merge core table ----------
core = games.merge(reviews, on="app_id", how="left").merge(spy, on="app_id", how="left")
core["review_ratio"] = core["positive"] / (core["positive"]+core["negative"])
core["total_reviews"] = core["total"]

core.to_pickle("data/core.pkl")
genres.to_pickle("data/genres.pkl")
tags.to_pickle("data/tags.pkl")
cats.to_pickle("data/cats.pkl")

print("Saved pickles.")
