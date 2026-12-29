import json
from datetime import date

import pytest
import requests
from conftest import FakeResponse
from pocketbase.errors import ClientResponseError

import MySpotifyStats as stats_module
import SpotifyStatsModel as model_module
import UpdateSpotifyStats as update_module
from Config import Config
from UpdateSpotifyStats import image_url, simplify_top_artists, update_all

LINK = {'spotify': 'link'}
ARTIST = {'name': 'A', 'id': '1', 'external_urls': LINK, 'images': []}
TRACK = {'name': 'T', 'id': '2', 'external_urls': LINK, 'artists': [ARTIST],
         'album': {'images': [{'url': 'big'}], 'release_date': '2020'}}
# covers all of 2025 but only part of 2026
HISTORY = [('2025-06-01T12:00:00Z', 1000, 'A'), ('2026-02-17T12:00:00Z', 1000, 'A')]


class FixedDate(date):
    @classmethod
    def today(cls):
        return cls(2026, 5, 1)


class FakePocketBase:
    '''Stores records in memory. Updates fail with error_status if the record is missing.'''
    def __init__(self, records, error_status=404):
        self.records = records
        self.error_status = error_status
        self.admins = self

    is_valid = True

    def auth_with_password(self, email, password):
        return self

    def collection(self, name):
        return self

    def update(self, record_id, body):
        if record_id not in self.records:
            raise ClientResponseError('error', status=self.error_status)
        self.records[record_id] = body

    def create(self, body):
        self.records[body['id']] = body


@pytest.fixture
def make_model(monkeypatch):
    def make(pocketbase, record_ids=None):
        monkeypatch.setattr(model_module, 'PocketBase', lambda address: pocketbase)
        return model_module.SpotifyStatsModel('url', 'stats', 'email', 'password', record_ids)
    return make


@pytest.fixture
def spotify(monkeypatch):
    monkeypatch.setattr(requests, 'post', lambda *a, **k: FakeResponse(200, {'access_token': 'A', 'expires_in': 3600}))
    monkeypatch.setattr(requests, 'get', lambda url, **k: FakeResponse(
        200, {'items': [ARTIST if url.endswith('artists') else TRACK]}))


def test_missing_records_are_created_with_their_id(make_model):
    records = {}
    model = make_model(FakePocketBase(records))
    model.update_stat('total_ms_listened', 5)
    model.update_stat('total_ms_listened', 6)
    record_id = model_module.DEFAULT_RECORD_IDS['total_ms_listened']
    assert list(records) == [record_id]
    assert json.loads(records[record_id]['value']) == {'total_ms_listened': 6}


def test_other_errors_do_not_create_records(make_model):
    records = {}
    with pytest.raises(ClientResponseError):
        make_model(FakePocketBase(records, error_status=403)).update_stat('total_ms_listened', 5)
    assert records == {}


def test_updates_every_stat(make_stats, make_model, spotify):
    records = {}
    stats = make_stats(HISTORY)
    assert update_all(stats, make_model(FakePocketBase(records)), date(2026, 5, 1)) == []
    assert set(records) == set(model_module.DEFAULT_RECORD_IDS.values())


def test_last_year_is_skipped_without_full_history(make_stats, make_model, spotify):
    records = {}
    stats = make_stats(HISTORY)
    assert update_all(stats, make_model(FakePocketBase(records)), date(2027, 1, 1)) == []
    ids = model_module.DEFAULT_RECORD_IDS
    skipped = {ids[label] for label in (
        'total_ms_listened_last_year', 'average_ms_listened', 'listening_clock_ly', 'weekday_hours_ly')}
    assert set(records) == set(ids.values()) - skipped


def test_spotify_failure_does_not_block_history_stats(make_stats, make_model, monkeypatch):
    monkeypatch.setattr(requests, 'post', lambda *a, **k: FakeResponse(503))
    records = {}
    stats = make_stats(HISTORY)
    failed = update_all(stats, make_model(FakePocketBase(records)), date(2026, 5, 1))
    assert failed == ['top_5_songs_recent', 'top_5_artists_recent']
    assert len(records) == len(model_module.DEFAULT_RECORD_IDS) - 2


def test_dry_run_prints_stats_without_connecting(make_stats, tmp_path, monkeypatch, capsys):
    make_stats(HISTORY)  # writes the export and a config file without Vault or PocketBase settings

    def fail(*args, **kwargs):
        raise AssertionError('a dry run must not connect')

    monkeypatch.setattr(stats_module, 'VaultConfig', fail)
    for name in ('VaultConfig', 'SpotifyStatsModel'):
        monkeypatch.setattr(update_module, name, fail)
    for name in ('get', 'post'):
        monkeypatch.setattr(requests, name, fail)
    monkeypatch.setattr('sys.argv', ['UpdateSpotifyStats.py', '--config', str(tmp_path / 'config.ini'), '--dry-run'])
    monkeypatch.setattr(update_module.dt, 'date', FixedDate)
    update_module.main()

    printed = {}
    for line in capsys.readouterr().out.splitlines():
        printed.update(json.loads(line))
    assert set(printed) == set(model_module.DEFAULT_RECORD_IDS) - set(update_module.SPOTIFY_API_STATS)
    assert printed['total_ms_listened'] == 2000


def test_missing_images_and_removed_fields():
    assert [image_url([{'url': 'a'}, {'url': 'b'}], i) for i in range(3)] == ['a', 'b', 'b']
    artist = simplify_top_artists([ARTIST])[0]
    assert artist['artist_image_64'] is None
    assert artist['artist_followers'] is None


def test_record_ids_from_config(tmp_path):
    path = tmp_path / 'config.ini'
    path.write_text('[PocketBase_Records]\ntotal_ms_listened = abc\n')
    assert Config(str(path)).get_record_ids(model_module.DEFAULT_RECORD_IDS) == {'total_ms_listened': 'abc'}
    path.write_text('[PocketBase_Records]\ntotal_typo = abc\n')
    with pytest.raises(ValueError, match='total_typo'):
        Config(str(path)).get_record_ids(model_module.DEFAULT_RECORD_IDS)
