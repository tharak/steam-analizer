import pandas as pd
import numpy as np

pd.set_option('display.width', 220)
pd.set_option('display.max_rows', 100)

core = pd.read_pickle("data/core.pkl")     # app_id, name, release_date, is_free, type, release_year, review_score, positive, negative, total, metacritic_score, owners_range, playtime_*, price, price_usd, owners_mid, review_ratio, total_reviews
genres = pd.read_pickle("data/genres.pkl")
tags = pd.read_pickle("data/tags.pkl")
cats = pd.read_pickle("data/cats.pkl")

CUR_YEAR = 2024

# Only keep rows with a valid app in core
valid_ids = set(core["app_id"])
genres = genres[genres["app_id"].isin(valid_ids)]
tags = tags[tags["app_id"].isin(valid_ids)]

core_small = core[["app_id","release_year","owners_mid","review_ratio","total_reviews","price_usd","playtime_median_forever"]]

def tagset_stats(df, label_col, min_games=25):
    m = df.merge(core_small, on="app_id", how="left")
    g = m.groupby(label_col).agg(
        n_games=("app_id","nunique"),
        median_owners=("owners_mid","median"),
        mean_owners=("owners_mid","mean"),
        median_review_ratio=("review_ratio","median"),
        median_reviews=("total_reviews","median"),
        median_price=("price_usd","median"),
        median_playtime=("playtime_median_forever","median"),
    ).reset_index()
    g = g[g["n_games"]>=min_games]
    # recent releases (last 3 full years: 2022-2024) vs prior 3 years (2019-2021)
    recent = m[m["release_year"].between(2022,2024)].groupby(label_col)["app_id"].nunique().rename("recent_3y")
    prior = m[m["release_year"].between(2019,2021)].groupby(label_col)["app_id"].nunique().rename("prior_3y")
    g = g.merge(recent, on=label_col, how="left").merge(prior, on=label_col, how="left")
    g["recent_3y"] = g["recent_3y"].fillna(0)
    g["prior_3y"] = g["prior_3y"].fillna(0)
    g["growth_pct"] = np.where(g["prior_3y"]>0, (g["recent_3y"]-g["prior_3y"])/g["prior_3y"]*100, np.nan)
    # opportunity score: demand (owners) x quality(review ratio) / supply(n_games, log-scaled)
    g["opportunity_score"] = (g["median_owners"].fillna(0)) * g["median_review_ratio"].fillna(0) / np.log1p(g["n_games"])
    return g.sort_values("opportunity_score", ascending=False)

print("="*100)
print("GENRE STATS (min 25 games)")
print("="*100)
gs = tagset_stats(genres, "genre", min_games=25)
print(gs.to_string(index=False))

print()
print("="*100)
print("TAG STATS (min 40 games) - top 60 by opportunity score")
print("="*100)
ts = tagset_stats(tags, "tag", min_games=40)
print(ts.head(60).to_string(index=False))

print()
print("="*100)
print("TAG STATS - top 40 by growth_pct (min 40 games, prior_3y>=5)")
print("="*100)
ts_growth = ts[ts["prior_3y"]>=5].sort_values("growth_pct", ascending=False)
print(ts_growth.head(40).to_string(index=False))

print()
print("="*100)
print("TAG STATS - highest median review_ratio (min 40 games, median_reviews>=20)")
print("="*100)
ts_quality = ts[ts["median_reviews"]>=20].sort_values("median_review_ratio", ascending=False)
print(ts_quality.head(40).to_string(index=False))

print()
print("="*100)
print("TAG STATS - highest median owners per game (demand), min 40 games")
print("="*100)
ts_demand = ts.sort_values("median_owners", ascending=False)
print(ts_demand.head(40).to_string(index=False))

gs.to_csv("data/genre_stats.csv", index=False)
ts.to_csv("data/tag_stats.csv", index=False)
