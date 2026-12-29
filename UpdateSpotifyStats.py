'''Calculates every stat and saves it to PocketBase. Use --dry-run to print the stats instead.'''
import argparse
import datetime as dt
import functools
import json
import logging
import sys

from Config import Config
from MySpotifyStats import MySpotifyStats
from SpotifyStatsModel import DEFAULT_RECORD_IDS, SpotifyStatsModel
from VaultConfig import VaultConfig

logger = logging.getLogger(__name__)

SPOTIFY_API_STATS = ('top_5_songs_recent', 'top_5_artists_recent')


class DryRunModel:
    '''Prints each stat as one line of JSON instead of saving it.'''
    def update_stat(self, label, value):
        print(json.dumps({label: value}))


def image_url(images, index):
    # Spotify lists images widest first, usually 640, 300 and 64 pixels.
    # Use the smallest one available if there are fewer, or None if there are none.
    if not images:
        return None
    return images[min(index, len(images) - 1)]['url']


def simplify_top_songs(top_songs):
    top_songs_simplified = []
    for track in top_songs:
        images = track['album'].get('images')
        top_songs_simplified.append({
            'artists': ', '.join(artist['name'] for artist in track['artists']),
            'track_name': track['name'],
            'track_id': track['id'],
            'track_link': track['external_urls']['spotify'],
            'track_image_640': image_url(images, 0),
            'track_image_300': image_url(images, 1),
            'track_image_64': image_url(images, 2),
            'track_release_date': track['album']['release_date'],
        })
    return top_songs_simplified


def simplify_top_artists(top_artists):
    top_artists_simplified = []
    for artist in top_artists:
        images = artist.get('images')
        top_artists_simplified.append({
            'artist_name': artist['name'],
            'artist_id': artist['id'],
            'artist_link': artist['external_urls']['spotify'],
            # Spotify no longer returns genres, popularity or followers for all apps
            'artist_genres': ', '.join(artist.get('genres') or []),
            'artist_popularity': artist.get('popularity'),
            'artist_followers': (artist.get('followers') or {}).get('total'),
            'artist_image_640': image_url(images, 0),
            'artist_image_300': image_url(images, 1),
            'artist_image_64': image_url(images, 2),
        })
    return top_artists_simplified


def update_all(stats, stats_model, today, use_spotify_api=True):
    '''Updates every stat independently. Returns the labels of the stats that failed.'''
    # beginning and end of last year
    start_date = dt.date(today.year - 1, 1, 1)
    end_date = dt.date(today.year - 1, 12, 31)

    # Only the stats that need Spotify fail if there is no valid token
    get_token = functools.cache(stats.get_access_token)

    updates = {
        'total_ms_listened': stats.get_total_listening,
        'top_5_songs_recent': lambda: simplify_top_songs(stats.get_top_tracks(get_token())),
        'top_5_artists_recent': lambda: simplify_top_artists(stats.get_top_artists(get_token())),
        'mom_ly_ms_listened': stats.get_total_listening_by_month,
        'top_artists_all_time': lambda: stats.analysis.get_top_artists(),
        'top_songs_all_time': lambda: stats.analysis.get_top_songs(),
        'top_albums_all_time': lambda: stats.analysis.get_top_albums(),
        'top_artist_by_year': lambda: stats.analysis.get_top_artist_by_year(),
        'new_artists_by_year': lambda: stats.analysis.get_new_artists_by_year(),
        'longest_streak_days': lambda: stats.analysis.get_longest_streak(),
    }
    if stats.has_full_history(start_date, end_date):
        updates.update({
            'total_ms_listened_last_year': lambda: stats.get_total_listening(start_date, end_date),
            'average_ms_listened': lambda: stats.get_average_listening(start_date, end_date),
            'listening_clock_ly': lambda: stats.get_hour_listened(start_date, end_date),
            'weekday_hours_ly': lambda: stats.analysis.get_weekday_hours(start_date, end_date),
        })
    else:
        # keep the published stats instead of overwriting them with 0 or a partial year
        logger.warning("Streaming history for %s is missing or incomplete. Skipping last year's stats. "
                       "Request a new export from Spotify.",
                       start_date.year)
    if not use_spotify_api:
        for label in SPOTIFY_API_STATS:
            del updates[label]

    failed = []
    for label, get_value in updates.items():
        try:
            stats_model.update_stat(label, get_value())
        except Exception as error:  # noqa: BLE001 - one failed stat must not stop the others
            logger.error("Could not update %s: %s", label, error)
            failed.append(label)
    return failed


def main():
    parser = argparse.ArgumentParser(description='Update Spotify Stats')
    parser.add_argument('--config', type=str, default='config.ini', help='Path to config file')
    parser.add_argument('--dry-run', action='store_true',
                        help='print the stats from the export without using Vault, the Spotify API or PocketBase')
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
    logging.getLogger('httpx').setLevel(logging.WARNING)

    if args.dry_run:
        logger.info("Dry run: nothing is saved. Skipping the Spotify API stats: %s", ', '.join(SPOTIFY_API_STATS))
        failed = update_all(MySpotifyStats(args.config), DryRunModel(), dt.date.today(), use_spotify_api=False)
    else:
        failed = update_all(*connect(args.config), dt.date.today())
    if failed:
        logger.error("%s stats failed: %s", len(failed), ', '.join(failed))
        sys.exit(1)


def connect(config_file):
    '''Returns the stats and the PocketBase model, using the settings in the config file.'''
    config = Config(config_file)
    vault_url = config.get_config_value('Vault', 'vault_url')
    vault_token = config.get_config_value('Vault', 'vault_token')
    pocketbase_secret_path = config.get_config_value('Vault', 'pocketbase_secret_path')
    vault_spotify_api_path = config.get_config_value('Vault', 'vault_spotify_api_path')
    mount_point = config.get_config_value('Vault', 'mount_point')
    verify_tls = config.get_verify_tls()
    vault = VaultConfig(vault_url, vault_token, verify_tls)

    stats = MySpotifyStats(config_file, vault_url, vault_token, vault_spotify_api_path, mount_point, verify_tls)
    stats_model = SpotifyStatsModel(
        config.get_config_value('PocketBase', 'POCKETBASE_URL'),
        config.get_config_value('PocketBase', 'POCKETBASE_COLLECTION_NAME'),
        vault.get_secret(pocketbase_secret_path, 'email', mount_point=mount_point),
        vault.get_secret(pocketbase_secret_path, 'password', mount_point=mount_point),
        config.get_record_ids(DEFAULT_RECORD_IDS),
    )

    return stats, stats_model


if __name__ == '__main__':
    main()
