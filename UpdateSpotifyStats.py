from MySpotifyStats import MySpotifyStats
from SpotifyStatsModel import SpotifyStatsModel
import datetime as dt
from Config import Config
from VaultConfig import VaultConfig
import argparse

def simplify_top_songs(top_songs):
    top_songs_simplified = []
    for track in top_songs:
        # artist name
        artists = ', '.join(artist['name'] for artist in track['artists'])
        # track name
        track_name = track['name']
        # track id
        track_id = track['id']
        # track link
        track_link = track['external_urls']['spotify']
        # track image 640 x 640
        track_image_640 = track['album']['images'][0]['url']
        # track image 300 x 300
        track_image_300 = track['album']['images'][1]['url']
        # track image 64 x 64
        track_image_64 = track['album']['images'][2]['url']
        # track release date
        track_release_date = track['album']['release_date']
        top_songs_simplified.append({
            'artists': artists,
            'track_name': track_name,
            'track_id': track_id,
            'track_link': track_link,
            'track_image_640': track_image_640,
            'track_image_300': track_image_300,
            'track_image_64': track_image_64,
            'track_release_date': track_release_date
        })
    return top_songs_simplified 

def simplify_top_artists(top_artists):
    top_artists_simplified = []
    for artist in top_artists:
        # artist name
        artist_name = artist['name']
        # artist id
        artist_id = artist['id']
        # artist link
        artist_link = artist['external_urls']['spotify']
        # Spotify no longer returns genres, popularity or followers for all apps
        # artist genres
        artist_genres = ', '.join(artist.get('genres') or [])
        # artist popularity
        artist_popularity = artist.get('popularity')
        # artist followers
        artist_followers = (artist.get('followers') or {}).get('total')
        # artist image 640 x 640
        artist_image_640 = artist['images'][0]['url']
        # artist image 300 x 300
        artist_image_300 = artist['images'][1]['url']
        # artist image 64 x 64
        artist_image_64 = artist['images'][2]['url']
        top_artists_simplified.append({
            'artist_name': artist_name,
            'artist_id': artist_id,
            'artist_link': artist_link,
            'artist_genres': artist_genres,
            'artist_popularity': artist_popularity,
            'artist_followers': artist_followers,
            'artist_image_640': artist_image_640,
            'artist_image_300': artist_image_300,
            'artist_image_64': artist_image_64
        })
    return top_artists_simplified




# take in argument for config file path
parser = argparse.ArgumentParser(description='Update Spotify Stats')
parser.add_argument('--config', type=str, default='config.ini', help='Path to config file')
args = parser.parse_args()

# set config file path
config_file_path = args.config

# load config
config = Config(config_file_path)

# 
# set config variables
vault_url = config.get_config_value('Vault', 'vault_url') 
vault_token = config.get_config_value('Vault', 'vault_token')
pocketbase_secret_path = config.get_config_value('Vault', 'pocketbase_secret_path')
vault_spotify_api_path = config.get_config_value('Vault', 'vault_spotify_api_path')
mount_point = config.get_config_value('Vault', 'mount_point')
verify_tls = config.get_verify_tls()

vault = VaultConfig(vault_url, vault_token, verify_tls)

# get pocketbase config from config file
pocketbase_url = config.get_config_value('PocketBase', 'POCKETBASE_URL')
collection_name = config.get_config_value('PocketBase', 'POCKETBASE_COLLECTION_NAME')

# get pocketbase admin email and password from vault
admin_email =  vault.get_secret(pocketbase_secret_path, 'email', mount_point=mount_point)
admin_password = vault.get_secret(pocketbase_secret_path, 'password', mount_point=mount_point)

stats = MySpotifyStats(config_file_path, vault_url, vault_token, vault_spotify_api_path, mount_point, verify_tls)
stats_model = SpotifyStatsModel(pocketbase_url, collection_name, admin_email, admin_password)


# get dates for beginning of last year and end of last year
start_date = dt.date(dt.datetime.now().year - 1, 1, 1)
end_date = dt.date(dt.datetime.now().year - 1, 12, 31)
# without plays for last year, keep the published stats instead of overwriting them with 0
has_last_year = stats.has_history(start_date, end_date)
if not has_last_year:
    print(f"Warning: no streaming history for {start_date.year}. Skipping last year's stats. Request a new export from Spotify.")
token = stats.get_access_token()

# # update total minutes listened to
total_ms_listened = stats.get_total_listening()
stats_model.update_total_ms_listened(total_ms_listened)

# update total minutes listened to last year
if has_last_year:
    total_ms_listened_last_year = stats.get_total_listening(start_date, end_date)
    stats_model.update_total_ms_listened_last_year(total_ms_listened_last_year)

# # update average minutes listened to
if has_last_year:
    average_ms_listened = stats.get_average_listening(start_date, end_date)
    stats_model.update_average_ms_listened(average_ms_listened)

# update top 5 songs listened to
top_5_songs_recent_raw = stats.get_top_tracks(token)
top_5_songs_recent = simplify_top_songs(top_5_songs_recent_raw)
stats_model.update_top_5_songs_recent(top_5_songs_recent)

# update top 5 artists listened to
top_5_artists_recent_raw = stats.get_top_artists(token)
top_5_artists_recent = simplify_top_artists(top_5_artists_recent_raw)
stats_model.update_top_5_artists_recent(top_5_artists_recent)

# # update month over month listening stats
month_over_month_listening_stats = stats.get_total_listening_by_month()
stats_model.update_mom_ly_ms_listened(month_over_month_listening_stats)

# # update listening clock for the year
if has_last_year:
    listening_clock = stats.get_hour_listened(start_date, end_date)
    stats_model.update_listening_clock_ly(listening_clock)
