from datetime import UTC, datetime, timedelta

import pytest
import requests
from conftest import FakeResponse

import SpotifyLogin
from SpotifyAuth import SpotifyAuth, SpotifyAuthError


def respond(monkeypatch, response):
    calls = []
    monkeypatch.setattr(requests, 'post', lambda *args, **kwargs: calls.append(kwargs) or response)
    return calls


def in_hours(hours):
    return (datetime.now(UTC) + timedelta(hours=hours)).isoformat()


def test_refreshed_token_is_stored_and_reused(vault, monkeypatch):
    vault.data.update(spotify_access_token='OLD', spotify_access_token_expiration=in_hours(-1))
    calls = respond(monkeypatch, FakeResponse(200, {'access_token': 'NEW', 'expires_in': 3600}))
    auth = SpotifyAuth(vault, 'path', 'mount')
    assert [auth.get_access_token(), auth.get_access_token()] == ['NEW', 'NEW']
    assert len(calls) == 1
    assert vault.data['spotify_refresh_token'] == 'REFRESH'


def test_new_refresh_token_replaces_the_old_one(vault, monkeypatch):
    respond(monkeypatch, FakeResponse(200, {'access_token': 'A', 'expires_in': 3600, 'refresh_token': 'R2'}))
    SpotifyAuth(vault, 'path', 'mount').get_access_token()
    assert vault.data['spotify_refresh_token'] == 'R2'


def test_expired_refresh_token_is_discarded(vault, monkeypatch):
    respond(monkeypatch, FakeResponse(400, {'error': 'invalid_grant'}))
    with pytest.raises(SpotifyAuthError, match='SpotifyLogin.py'):
        SpotifyAuth(vault, 'path', 'mount').get_access_token()
    assert vault.data['spotify_refresh_token'] == ''


@pytest.mark.parametrize('response', [
    FakeResponse(503), FakeResponse(429, {}), FakeResponse(400, {'error': 'invalid_client'}),
])
def test_other_errors_keep_the_refresh_token(vault, monkeypatch, response):
    respond(monkeypatch, response)
    with pytest.raises(SpotifyAuthError):
        SpotifyAuth(vault, 'path', 'mount').get_access_token()
    assert vault.data['spotify_refresh_token'] == 'REFRESH'


def test_warns_before_authorization_expires(vault, monkeypatch, caplog):
    vault.data['spotify_authorized_at'] = in_hours(-170 * 24)
    respond(monkeypatch, FakeResponse(200, {'access_token': 'A', 'expires_in': 3600}))
    SpotifyAuth(vault, 'path', 'mount').get_access_token()
    assert 'authorization expires' in caplog.text


def test_login_response_is_validated():
    assert SpotifyLogin.read_code('code=C&state=S', 'S') == 'C'
    with pytest.raises(SpotifyAuthError, match='does not match'):
        SpotifyLogin.read_code('code=C&state=other', 'S')
    with pytest.raises(SpotifyAuthError, match='access_denied'):
        SpotifyLogin.read_code('error=access_denied&state=S', 'S')
