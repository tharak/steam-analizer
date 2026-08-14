# Update batch — 2026-08-14

A demo extension of the October 2024 snapshot, collected with
[`fetch_steam_update.py`](../../fetch_steam_update.py), which reproduces the
original dataset's inferred collection pipeline: Steam store search (to find
app ids released after the snapshot) → `store.steampowered.com/api/appdetails`
→ `store.steampowered.com/appreviews` → `steamspy.com/api.php`. Output uses
the same table schema and CSV dialect (all fields quoted, backslash-escaped
inner quotes) as the original zips, so it loads with the same parser options.

140 games across two batches:

- **80 games released the same day as collection.** SteamSpy hadn't indexed
  them yet — `tags.csv`, `owners_range`, `developer`/`publisher` come back
  essentially empty. This is expected: SteamSpy needs real player activity
  and community tag votes to populate those fields, not a pipeline bug.
- **60 games released ~4-5 weeks earlier**, to demonstrate the pipeline with
  data SteamSpy has actually caught up on — tags, owners, and review counts
  populate for titles that picked up any traction; still blank for ones that
  didn't (also expected — most indie releases get little to no traction).

## Scaling this up

Rerunning `fetch_steam_update.py` against the full catalog (~140k app ids) is
not something to do in one sitting: Steam's store API and SteamSpy are both
informally rate-limited, so a full pass is realistically a multi-day job.
This batch exists to prove the pipeline reproduces the schema correctly, not
as a full refresh — see the main repo's `fetch_steam_update.py` docstring for
the rate-limit assumptions.
