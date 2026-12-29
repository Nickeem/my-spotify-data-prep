import json

import pytest

import MySpotifyStats as stats_module


class FakeVault:
    def __init__(self, data):
        self.data = data

    def get_secret(self, path, key, mount_point, default=None):
        return self.data.get(key, default)

    def update_secrets(self, path, values, mount_point):
        self.data.update(values)


class FakeResponse:
    def __init__(self, status_code, body=None, headers=None):
        self.status_code = status_code
        self.body = body
        self.headers = headers or {}
        self.text = json.dumps(body)

    def json(self):
        if self.body is None:
            raise ValueError
        return self.body


@pytest.fixture
def vault():
    return FakeVault({
        'spotify_client_id': 'id',
        'spotify_client_secret': 'secret',
        'spotify_redirect_uri': 'http://127.0.0.1:8000/callback',
        'spotify_refresh_token': 'REFRESH',
    })


@pytest.fixture
def make_stats(tmp_path, monkeypatch, vault):
    '''Builds MySpotifyStats from (timestamp, ms_played, artist, track, album) rows. Track and album are optional.'''
    monkeypatch.setattr(stats_module, 'VaultConfig', lambda *args: vault)

    def make(rows):
        names = ('ts', 'ms_played', 'master_metadata_album_artist_name', 'master_metadata_track_name',
                 'master_metadata_album_album_name')
        history = [dict(zip(names, (*row, *('Track', 'Album')[len(row) - 3:]), strict=True)) for row in rows]
        (tmp_path / 'Streaming_History_Audio_0.json').write_text(json.dumps(history))
        config = tmp_path / 'config.ini'
        config.write_text(f'[Spotify_Data]\nspotify_streaming_history_path = {tmp_path}\n')
        return stats_module.MySpotifyStats(str(config), 'url', 'token', 'path', 'mount')

    return make
