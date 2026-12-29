'''Loads the Spotify export, calculates the listening totals and reads the top items from the Spotify API.'''
from datetime import date
from functools import cached_property
from pathlib import Path

import pandas as pd

from Config import Config
from ListeningAnalysis import ListeningAnalysis
from SpotifyApi import spotify_get
from SpotifyAuth import SpotifyAuth
from VaultConfig import VaultConfig

TIME_ZONE = 'America/Barbados'


class MySpotifyStats:
    '''
    Listening stats from the Spotify export and the Spotify API.

    All listening times are in milliseconds, and all dates and hours are in Barbados time.
    Date ranges include both ends. Without a range, the whole export is used.
    '''

    def __init__(self, config_file, vault_url=None, vault_token=None, vault_spotify_api_path=None, mount_point=None,
                 verify_tls=True):
        # The Vault settings are only needed for the stats that use the Spotify API
        self.vault_settings = (vault_url, vault_token, verify_tls)
        self.vault_spotify_api_path = vault_spotify_api_path
        self.mount_point = mount_point
        self.config = Config(config_file)
        self.setup()

    def setup(self):
        '''Loads every audio history file in the export folder into streaming_history_df.'''
        folder = Path(self.config.get_config_value('Spotify_Data', 'SPOTIFY_STREAMING_HISTORY_PATH'))
        files = sorted(folder.glob('*Streaming_History_Audio*'))

        history = pd.concat([pd.read_json(file) for file in files], ignore_index=True)
        # The export repeats some rows exactly. Count them once
        history = history.drop_duplicates(ignore_index=True)

        history['ts'] = pd.to_datetime(history['ts'])
        history['ts_bb'] = history['ts'].dt.tz_convert(TIME_ZONE)
        history['ts_day_bb'] = history['ts_bb'].dt.date
        self.streaming_history_df = history

    @cached_property
    def auth(self):
        # Reads the Spotify secrets from Vault the first time a token is needed
        return SpotifyAuth(VaultConfig(*self.vault_settings), self.vault_spotify_api_path, self.mount_point)

    @cached_property
    def analysis(self):
        '''The stats that need more than a total, such as top lists and streaks.'''
        return ListeningAnalysis(self.streaming_history_df)

    # Spotify API

    def get_access_token(self):
        return self.auth.get_access_token()

    def get_top_item(self, token, content_type, time_range='short_term', limit=5):
        '''
        Returns the user's top items from Spotify.

        Parameters:
        token (str): The Spotify access token.
        content_type (str): 'tracks' or 'artists'.
        time_range (str): 'short_term' (about 4 weeks), 'medium_term' (about 6 months) or 'long_term' (about a year).
        limit (int): How many items to return, up to 50.
        '''
        params = {'time_range': time_range, 'limit': limit}
        return spotify_get(f'me/top/{content_type}', token, params).get('items')

    def get_top_tracks(self, token, time_range='short_term', limit=5):
        return self.get_top_item(token, 'tracks', time_range, limit)

    def get_top_artists(self, token, time_range='short_term', limit=5):
        return self.get_top_item(token, 'artists', time_range, limit)

    # Streaming history

    def _history_between(self, range_start: date | None, range_end: date | None) -> pd.DataFrame:
        history = self.streaming_history_df
        if range_start is None or range_end is None:
            return history
        return history[history['ts_day_bb'].between(range_start, range_end)]

    def has_full_history(self, range_start: date, range_end: date) -> bool:
        '''
        Returns True if the export has plays in the range and continues past its end.

        A play on the last day is not enough, because the export could have been made during that day.
        Gaps inside the range, such as a missing export file, are not detected.
        '''
        days = self.streaming_history_df['ts_day_bb']
        return bool(days.between(range_start, range_end).any() and days.max() > range_end)

    def get_total_listening(self, range_start: date | None = None, range_end: date | None = None) -> int:
        '''Returns the total listening time.'''
        return int(self._history_between(range_start, range_end)['ms_played'].sum())

    def get_total_listening_by_month(self, year: int | None = None) -> dict[str, int]:
        '''Returns listening time by month. Each key is the last day of the month, such as 2025-01-31.'''
        history = self.streaming_history_df
        if year is not None:
            history = history[history['ts_bb'].dt.year == year]

        end_of_month = (history['ts_bb'].dt.date + pd.offsets.MonthEnd(0)).rename('end_of_month')
        totals = history.groupby(end_of_month)['ms_played'].sum()
        totals.index = totals.index.astype(str)
        return totals.to_dict()

    def get_average_listening(self, range_start: date | None = None, range_end: date | None = None) -> float:
        '''Returns the average listening time per day, counting days without any plays.'''
        history = self._history_between(range_start, range_end)
        if history.empty:
            return 0.0

        if range_start is None or range_end is None:
            range_start, range_end = history['ts_day_bb'].min(), history['ts_day_bb'].max()
        total_days = (range_end - range_start).days + 1
        return float(history['ms_played'].sum() / total_days)

    def get_hour_listened(self, range_start: date | None = None, range_end: date | None = None) -> dict[int, int]:
        '''Returns listening time by hour of the day, from 0 to 23. Hours without any plays are left out.'''
        history = self._history_between(range_start, range_end)
        return history.groupby(history['ts_bb'].dt.hour.rename('hour'))['ms_played'].sum().to_dict()

    def get_artist_listening_time(self, artist_name: str, range_start: date | None = None,
                                  range_end: date | None = None) -> int:
        '''Returns the listening time for one artist. The full name must match, ignoring case. Not published.'''
        history = self._history_between(range_start, range_end)
        is_artist = history['master_metadata_album_artist_name'].str.casefold() == artist_name.casefold()
        return int(history.loc[is_artist, 'ms_played'].sum())
