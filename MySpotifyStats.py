import os
from datetime import date
from functools import cached_property

import pandas as pd

from Config import Config
from ListeningAnalysis import ListeningAnalysis
from SpotifyApi import spotify_get
from SpotifyAuth import SpotifyAuth
from VaultConfig import VaultConfig


class MySpotifyStats:
    streaming_history_path = None # Path to the Spotify streaming history files 


    def __init__(self, config_file, vault_url=None, vault_token=None, vault_spotify_api_path=None, mount_point=None,
                 verify_tls=True):
        # The Vault settings are only needed for the stats that use the Spotify API
        self.vault_settings = (vault_url, vault_token, verify_tls)
        self.vault_spotify_api_path = vault_spotify_api_path
        self.mount_point = mount_point
        self.CONFIG_FILE = config_file # Path to the config file. Config file should be in the same directory as this script.
        self.config = Config(self.CONFIG_FILE)
        self.setup()

    def setup(self):
        self.streaming_history_path = self.config.get_config_value('Spotify_Data', 'SPOTIFY_STREAMING_HISTORY_PATH')

        # get all files in directory like Streaming_History_Auddio in name
        streaming_history_files = [f for f in os.listdir(self.streaming_history_path) if 'Streaming_History_Audio' in f]
        
        # streaming history files list
        self.streaming_history_files = [os.path.join(self.streaming_history_path, f) for f in streaming_history_files]

        # stremaing history df
        self.streaming_history_df = pd.concat([pd.read_json(f) for f in self.streaming_history_files], ignore_index=True)
        # The export repeats some rows exactly. Count them once
        self.streaming_history_df = self.streaming_history_df.drop_duplicates(ignore_index=True)

        # Convert the 'ts' column to datetime and add 'ts_bb' column
        self.streaming_history_df['ts'] = pd.to_datetime(self.streaming_history_df['ts'])
        self.streaming_history_df['ts_bb'] = self.streaming_history_df['ts'].dt.tz_convert('America/Barbados')
        self.streaming_history_df['ts_day_bb'] = self.streaming_history_df['ts_bb'].dt.date 

    

    @cached_property
    def auth(self):
        # Reads the Spotify secrets from Vault the first time a token is needed
        return SpotifyAuth(VaultConfig(*self.vault_settings), self.vault_spotify_api_path, self.mount_point)

    @cached_property
    def analysis(self):
        return ListeningAnalysis(self.streaming_history_df)

    def get_top_item(self, token, content_type, time_range='short_term', limit=5):
        # This function retrieves the user's top tracks or artists from Spotify.
        params = {'time_range': time_range, 'limit': limit}
        return spotify_get(f'me/top/{content_type}', token, params).get('items')

    def get_top_tracks(self, token, time_range='short_term', limit=5):
        # This function retrieves the user's top tracks from Spotify.
        return self.get_top_item(token, 'tracks', time_range, limit)
    
    def get_top_artists(self, token, time_range='short_term', limit=5):
        # This function retrieves the user's top artists from Spotify.
        return self.get_top_item(token, 'artists', time_range, limit)

    
    def spotify_artist_search(self, token, artist_name):
        '''
        This function searches for an artist on Spotify by name.
        It returns the first artist object found.
        
        Parameters:
        token (str): The Spotify API token.
        artist_name (str): The name of the artist to search for.
        
        Returns:
        dict: The first artist object found in the search results. Object contains the artist's name, id, images genres, uri etc. Reference https://developer.spotify.com/documentation/web-api/reference/search
        
        
        '''

        params = {'q': artist_name, 'type': 'artist', 'limit': 1}
        artist_obj = spotify_get('search', token, params).get('artists', {}).get('items', [])
        return artist_obj[0] if artist_obj else None

    def has_full_history(self, range_start, range_end) -> bool:
        # True if the export contains plays between the two dates (inclusive) and continues past the end.
        # A play on the last day is not enough, because the export could have been made during that day.
        days = self.streaming_history_df['ts_day_bb']
        return bool(days.between(range_start, range_end).any() and days.max() > range_end)

    def get_total_listening(self, range_start: date | None=None, range_end: date | None=None) -> int:
        # Work on a copy of the DataFrame to avoid modifying the original
        df_copy = self.streaming_history_df.copy()

        if range_start is not None and range_end is not None:
            # Filter the DataFrame for the specified date range
            mask = (df_copy['ts_day_bb'] >= range_start) & (df_copy['ts_day_bb'] <= range_end)
            df_copy = df_copy.loc[mask]

        total_listening_ms = df_copy['ms_played'].sum()
        return int(total_listening_ms)
    
    def get_total_listening_by_month(self, year: int | None=None) -> dict:
        # Work on a copy of the DataFrame to avoid modifying the original
        df_copy = self.streaming_history_df.copy()

        if year is not None:
            # Filter the DataFrame for the specified yea
            df_copy = df_copy[df_copy['ts_bb'].dt.year == year]

        # Create column for end of month of date
        df_copy['end_of_month'] = df_copy['ts_bb'].dt.date + pd.offsets.MonthEnd(0)

        # Group by end of month and sum the ms_played column
        listening_month_df = df_copy.groupby(['end_of_month'])['ms_played'].sum()
        listening_month_df.index = listening_month_df.index.astype(str)  # Convert the index to string format
        return listening_month_df.to_dict()

    def get_average_listening(self, range_start: date | None=None, range_end: date | None=None) -> float:
        # Work on a copy of the DataFrame to avoid modifying the original
        df_copy = self.streaming_history_df.copy()

        if range_start is not None and range_end is not None:
            # Filter the DataFrame for the specified date range
            mask = (df_copy['ts_day_bb'] >= range_start) & (df_copy['ts_day_bb'] <= range_end)
            df_copy = df_copy.loc[mask]

        if df_copy.empty:
            return 0.0

        total_listening_ms = df_copy['ms_played'].sum()
        if range_start is None or range_end is None:
            range_start, range_end = df_copy['ts_day_bb'].min(), df_copy['ts_day_bb'].max()
        # Count every day in the range, including days without any plays
        total_days = (range_end - range_start).days + 1
        average_listening_ms = total_listening_ms / total_days if total_days > 0 else 0
        return float(average_listening_ms)

    def get_hour_listened(self, range_start: date | None=None, range_end: date | None=None):
        # Work on a copy of the DataFrame to avoid modifying the original
        df_copy = self.streaming_history_df.copy()

        if range_start is not None and range_end is not None:
            # Filter the DataFrame for the specified date range
            mask = (df_copy['ts_day_bb'] >= range_start) & (df_copy['ts_day_bb'] <= range_end)
            df_copy = df_copy.loc[mask]

        # Create a new column for the hour of the day
        df_copy['hour'] = df_copy['ts_bb'].dt.hour

        # Group by hour and sum the ms_played column
        listening_hour_df = df_copy.groupby(['hour'])['ms_played'].sum()
        return listening_hour_df.to_dict()
    

    def get_artist_listening_time(self, artist_name, range_start: date | None=None, range_end: date | None=None) -> int:
        '''
        This function retrieves the total listening time for a specific artist within a specified date range.
        
        Parameters:
        artist_name (str): The name of the artist to search for.
        range_start (datetime.date): The start date of the range (inclusive).
        range_end (datetime.date): The end date of the range (inclusive).
        
        Returns:
        int: The total listening time in milliseconds for the specified artist within the date range.
        '''
        
        # Work on a copy of the DataFrame to avoid modifying the original
        df_copy = self.streaming_history_df.copy()

        if range_start is not None and range_end is not None:
            # Filter the DataFrame for the specified date range
            mask = (df_copy['ts_day_bb'] >= range_start) & (df_copy['ts_day_bb'] <= range_end)
            df_copy = df_copy.loc[mask]

        # Filter the DataFrame for the specified artist
        mask = df_copy['master_metadata_album_artist_name'].str.casefold() == artist_name.casefold()
        df_artist = df_copy.loc[mask]

        # Calculate total listening time in minutes
        total_listening_ms = df_artist['ms_played'].sum()
        
        return total_listening_ms

    def get_access_token(self):
        return self.auth.get_access_token()
