'''Listening statistics calculated from the Spotify export only, without the Spotify API.'''
from datetime import timedelta

import pandas as pd

# A song counts as played after 30 seconds. Listening time includes shorter plays.
MIN_PLAY_MS = 30_000
# Years with fewer plays than this are left out of the yearly stats
MIN_YEAR_PLAYS = 1000

COLUMNS = {
    'master_metadata_track_name': 'track',
    'master_metadata_album_artist_name': 'artist',
    'master_metadata_album_album_name': 'album',
}


class ListeningAnalysis:
    def __init__(self, history):
        '''
        Parameters:
        history (DataFrame): The export, as loaded by MySpotifyStats: without duplicate rows, and with the
            ts_bb and ts_day_bb columns.
        '''
        self.history = history
        # Podcasts and other plays without an artist are left out of the music stats
        music = self.history.rename(columns=COLUMNS).dropna(subset=['artist'])
        self.music = music.assign(year=music['ts_bb'].dt.year)
        self.plays = self.music[self.music['ms_played'] >= MIN_PLAY_MS]

        self.last_day = self.history['ts_day_bb'].max()
        year_sizes = self.music.groupby('year').size()
        self.years = [int(year) for year in year_sizes[year_sizes >= MIN_YEAR_PLAYS].index]

    def _is_complete(self, year):
        # The export must cover the year from January until after December 31
        first_month = self.music.loc[self.music['year'] == year, 'ts_bb'].min().month
        return bool(first_month == 1 and self.last_day.year > year)

    def _top_by_time(self, keys, limit):
        totals = self.music.groupby(keys)['ms_played'].sum().reset_index()
        # Sort ties by name so that the order never changes between runs
        totals = totals.sort_values(['ms_played', *keys], ascending=[False] + [True] * len(keys)).head(limit)
        return [{**{key: row[key] for key in keys}, 'ms_played': int(row['ms_played'])}
                for row in totals.to_dict('records')]

    def get_top_artists(self, limit=10):
        return self._top_by_time(['artist'], limit)

    def get_top_albums(self, limit=10):
        return self._top_by_time(['album', 'artist'], limit)

    def get_top_songs(self, limit=10):
        # The same song on different albums is counted as one song
        counts = self.plays.groupby(['track', 'artist']).size().reset_index(name='plays')
        counts = counts.sort_values(['plays', 'track', 'artist'], ascending=[False, True, True]).head(limit)
        return [{**row, 'plays': int(row['plays'])} for row in counts.to_dict('records')]

    def get_top_artist_by_year(self):
        totals = self.music.groupby(['year', 'artist'])['ms_played'].sum().reset_index()
        totals = totals.sort_values(['ms_played', 'artist'], ascending=[False, True])
        result = []
        for year in self.years:
            top = totals[totals['year'] == year].iloc[0]
            result.append({
                'year': year,
                'artist': top['artist'],
                'ms_played': int(top['ms_played']),
                'complete': self._is_complete(year),
            })
        return result

    def get_new_artists_by_year(self):
        '''
        Counts the artists first played in each year. The first year is left out, because every artist is new in it.
        top_artist is the new artist with the most listening time since then.
        '''
        artists = self.plays.groupby('artist').agg(first_year=('year', 'min')).reset_index()
        artists = artists.merge(self.music.groupby('artist')['ms_played'].sum().reset_index(), on='artist')
        artists = artists.sort_values(['ms_played', 'artist'], ascending=[False, True])
        result = []
        for year in self.years[1:]:
            new = artists[artists['first_year'] == year]
            result.append({
                'year': year,
                'new_artists': len(new),
                'top_artist': None if new.empty else new.iloc[0]['artist'],
                'complete': self._is_complete(year),
            })
        return result

    def get_longest_streak(self):
        '''Returns the most days in a row with at least one song played.'''
        longest = current = 0
        previous = None
        for day in sorted(self.plays['ts_day_bb'].unique()):
            current = current + 1 if previous is not None and day - previous == timedelta(days=1) else 1
            longest = max(longest, current)
            previous = day
        return longest

    def get_weekday_hours(self, range_start, range_end):
        '''Returns listening time as 7 lists, Monday first, of 24 hours each.'''
        in_range = self.history[self.history['ts_day_bb'].between(range_start, range_end)]
        times = in_range['ts_bb'].dt
        totals = in_range.groupby([times.day_of_week.rename('weekday'), times.hour.rename('hour')])['ms_played'].sum()
        index = pd.MultiIndex.from_product([range(7), range(24)])
        values = [int(ms) for ms in totals.reindex(index, fill_value=0)]
        return [values[i:i + 24] for i in range(0, len(values), 24)]
