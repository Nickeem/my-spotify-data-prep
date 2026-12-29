'''Saves the stats to PocketBase, one record per stat.'''
import json
import logging

from pocketbase import PocketBase
from pocketbase.errors import ClientResponseError

logger = logging.getLogger(__name__)

# PocketBase record ID for each stat. Override them in the [PocketBase_Records] section of the config file.
DEFAULT_RECORD_IDS = {
    'total_ms_listened': 'k79p34vx2t81ppm',
    'total_ms_listened_last_year': 'g1u3v64la2ufpyx',
    'average_ms_listened': 'cvcl26dhoq3698a',
    'top_5_songs_recent': 'ncdzc3y1paeayj4',
    'top_5_artists_recent': '3726130j114pzzm',
    'mom_ly_ms_listened': '723y18jg6z2srvx',
    'listening_clock_ly': '7pc06xg3ix8c847',
    'top_artists_all_time': 'pvkla0u07zod3xn',
    'top_songs_all_time': 'xh8w33kbnt22497',
    'top_albums_all_time': 'zlgzum3arlloc61',
    'top_artist_by_year': 'hhq0lgxmdidsasb',
    'new_artists_by_year': 'mlh5901ll1803t4',
    'longest_streak_days': 'd1g0vy1wmqhy8xx',
    'weekday_hours_ly': 'rr8xthuyq5n1nam',
}


class SpotifyStatsModel:
    def __init__(self, address, collection_name, admin_email, admin_password, record_ids=None):
        self.collection_name = collection_name
        self.record_ids = {**DEFAULT_RECORD_IDS, **(record_ids or {})}
        self.pb = PocketBase(address)

        # authenticate with the PocketBase server
        admin_data = self.pb.admins.auth_with_password(admin_email, admin_password)
        if not admin_data.is_valid:
            raise RuntimeError("Failed to authenticate with PocketBase server. Check your credentials.")

    def update_stat(self, label, value):
        '''
        Saves the value of a stat, creating its record if it does not exist.

        Parameters:
        label (str): The name of the stat, a key of DEFAULT_RECORD_IDS.
        value: The new value. Must be JSON serializable.
        '''
        record_id = self.record_ids[label]
        collection = self.pb.collection(self.collection_name)
        body = {"value": json.dumps({label: value})}
        try:
            collection.update(record_id, body)
        except ClientResponseError as error:
            if error.status != 404:
                raise
            collection.create({"id": record_id, **body})
            logger.info("Created missing record %s for %s", record_id, label)
        logger.info("Updated %s", label)
