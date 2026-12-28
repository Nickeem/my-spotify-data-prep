import pytest
import requests
from conftest import FakeResponse

import SpotifyApi
from SpotifyApi import SpotifyApiError, spotify_get


@pytest.fixture
def api(monkeypatch):
    '''Queues responses. Records the waits instead of sleeping.'''
    waits = []
    monkeypatch.setattr(SpotifyApi.time, 'sleep', waits.append)

    def queue(*responses):
        remaining = list(responses)
        monkeypatch.setattr(requests, 'get', lambda *args, **kwargs: remaining.pop(0))
        return waits, remaining

    return queue


def test_retries_after_rate_limit(api):
    waits, _ = api(FakeResponse(429, {}, {'Retry-After': '7'}), FakeResponse(200, {'ok': 1}))
    assert spotify_get('me', 'T') == {'ok': 1}
    assert waits == [7]


def test_stops_after_max_retries(api):
    waits, _ = api(*[FakeResponse(429, {})] * 4)
    with pytest.raises(SpotifyApiError, match='rate limit'):
        spotify_get('me', 'T')
    assert len(waits) == 3


@pytest.mark.parametrize('response, message', [
    (FakeResponse(429, {'error': {'reason': 'QUOTA_EXCEEDED'}}, {'Retry-After': '5'}), 'quota'),
    (FakeResponse(429, {}, {'Retry-After': '9999'}), '9999'),
    (FakeResponse(403, {}), '403'),
])
def test_does_not_retry(api, response, message):
    waits, _ = api(response)
    with pytest.raises(SpotifyApiError, match=message):
        spotify_get('me', 'T')
    assert waits == []
