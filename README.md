# My Spotify stats

Calculates statistics from my Spotify listening history and publishes them to [PocketBase](https://pocketbase.io).
My website shows them at [nickeem.dev/daily-driver](https://nickeem.dev/daily-driver).

## How it works

```mermaid
flowchart LR
    export[Spotify export] --> update[UpdateSpotifyStats.py]
    api[Spotify Web API] --> update
    vault[HashiCorp Vault] <-->|logins and tokens| update
    update --> pocketbase[PocketBase]
    pocketbase --> site[Website]
```

Most stats come from a Spotify export, which is a set of JSON files with every play. Only the recent top songs and
artists come from the Spotify Web API. Each stat is saved as one PocketBase record.

## Setup

You need Python 3.11 or later, a PocketBase server (0.23 or later) and a Vault server with a KV version 2 secrets
engine.

### 1. Install

```
git clone https://github.com/Nickeem/my-spotify-data-prep.git
cd my-spotify-data-prep
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

On macOS or Linux, activate the environment with `source venv/bin/activate`.

### 2. Get your Spotify export

Request your **extended streaming history** on Spotify's [account privacy page](https://www.spotify.com/account/privacy/)
and unzip it when it arrives. Only the `Streaming_History_Audio_*.json` files are used.

### 3. Create `config.ini`

Copy `config.example.ini` to `config.ini` and fill in the values. Git ignores `config.ini`, because it contains your
Vault token.

At this point you can try a [dry run](#dry-run). It only needs `spotify_streaming_history_path`.

### 4. Add the secrets to Vault

Create two secrets, at the paths set in `config.ini`. The Vault token needs permission to read both, and to update the
Spotify one.

| Setting | Keys |
|---|---|
| `pocketbase_secret_path` | `email` and `password` of a PocketBase superuser |
| `vault_spotify_api_path` | `spotify_client_id`, `spotify_client_secret` and `spotify_redirect_uri` |

The Spotify values come from an app in the [Spotify developer dashboard](https://developer.spotify.com/dashboard). Use
`http://127.0.0.1:8000/callback` as the redirect URI, both there and in Vault. Spotify does not allow `localhost`.

The scripts add the token keys to the Spotify secret and keep them up to date.

### 5. Create the PocketBase collection

Create a collection with a JSON field named `value`. The records are created on the first run. If you add other fields,
they must be optional, because the script only sets `id` and `value`.

A website that reads the stats without logging in needs public access to the collection, so treat everything in it as
public.

## Usage

### Log in to Spotify

```
python SpotifyLogin.py
```

This opens a browser and saves the tokens in Vault. The authorization lasts 6 months, and the update script warns you
in the last 14 days.

### Dry run

```
python UpdateSpotifyStats.py --dry-run
```

Prints each stat from the export as one line of JSON without saving anything. It does not connect to Vault, Spotify or
PocketBase, so it leaves out the two Spotify API stats and does not test those connections.

### Update the stats

```
python UpdateSpotifyStats.py
```

This overwrites the published stats. Each one updates independently: if any fail, the rest still update and the script
exits with code 1.

All of these commands accept `--config <path>` to use another config file.

## Stats

Listening times are in milliseconds. Dates and hours are in Barbados time (`TIME_ZONE` in `MySpotifyStats.py`).

| Label | Content | Value |
|---|---|---|
| `total_ms_listened` | All-time listening | Number |
| `mom_ly_ms_listened` | Listening in every month, not only last year | `{"2025-01-31": ms, ...}` |
| `top_artists_all_time` | Top 10 by listening time | `[{artist, ms_played}, ...]` |
| `top_albums_all_time` | Top 10 by listening time | `[{album, artist, ms_played}, ...]` |
| `top_songs_all_time` | Top 10 by number of plays | `[{track, artist, plays}, ...]` |
| `top_artist_by_year` | Most played artist of each year, by time | `[{year, artist, ms_played, complete}, ...]` |
| `new_artists_by_year` | Artists first played in each year, and the one with the most listening since | `[{year, new_artists, top_artist, complete}, ...]` |
| `longest_streak_days` | Most days in a row with a song played | Number |
| `total_ms_listened_last_year` | Last year's listening | Number |
| `average_ms_listened` | Last year's average per day, including days without plays | Number |
| `listening_clock_ly` | Last year by hour of the day, without empty hours | `{"0": ms, ..., "23": ms}` |
| `weekday_hours_ly` | Last year by weekday and hour | 7 lists, Monday first, of 24 numbers |
| `top_5_songs_recent` | Spotify API: top 5 songs of about the last 4 weeks | List of songs with links and images |
| `top_5_artists_recent` | Spotify API: top 5 artists of about the last 4 weeks | List of artists with links and images |

### How plays are counted

- Exact duplicate rows in the export are counted once.
- A song counts as played after 30 seconds. Listening time includes shorter plays.
- Podcasts count toward the totals, averages, months and hours, but not toward the top lists, yearly stats or streak.
- "Last year" is the previous calendar year. Its four stats are skipped, keeping the published values, until the export
  contains plays after December 31.
- The yearly stats leave out years with fewer than 1,000 plays. `complete` is `false` if the export does not cover the
  whole year. `new_artists_by_year` also leaves out the first year, because every artist is new in it.

## Development

| File | Purpose |
|---|---|
| `UpdateSpotifyStats.py` | Command that updates every stat |
| `SpotifyLogin.py` | Command that authorizes the app with Spotify |
| `MySpotifyStats.py` | Loads the export, calculates totals and reads the top items from Spotify |
| `ListeningAnalysis.py` | Calculates the top lists, yearly stats, streak and weekday hours |
| `SpotifyStatsModel.py` | Saves stats to PocketBase and holds the record IDs |
| `SpotifyAuth.py` | Gets, refreshes and stores the Spotify tokens |
| `SpotifyApi.py` | Calls the Spotify Web API and handles rate limits |
| `VaultConfig.py`, `Config.py` | Read Vault secrets and `config.ini` |

Run the checks that CI runs on every pull request:

```
pip install -r requirements-dev.txt
ruff check .
pytest
```

The tests use made-up plays and fake services, so they need no export, config file or network.

### Add a stat

1. Write the calculation in `ListeningAnalysis.py`, or in `MySpotifyStats.py` if it is a simple total. It must return
   values that can be converted to JSON.
2. Add it to `update_all()` in `UpdateSpotifyStats.py` with a new label. If it covers last year, put it with the stats
   that need the full year.
3. Add the label to `DEFAULT_RECORD_IDS` in `SpotifyStatsModel.py`, with a new record ID of 15 lowercase letters and
   digits.
4. Add tests and a row to the table above, then check the result with a dry run.

### Privacy

The export contains IP addresses and countries. Never commit it or `config.ini`, and never publish those fields.
