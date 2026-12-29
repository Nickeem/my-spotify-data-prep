'''Calls the Spotify Web API.'''
import logging
import time

import requests

API_URL = "https://api.spotify.com/v1"
REQUEST_TIMEOUT = 30  # seconds
MAX_RETRIES = 3
MAX_RETRY_WAIT = 60  # seconds. Fail instead of waiting longer than this.

logger = logging.getLogger(__name__)


class SpotifyApiError(Exception):
    pass


def spotify_get(path, token, params=None):
    '''Calls the Spotify Web API, waiting and retrying when rate limited.'''
    for attempt in range(MAX_RETRIES + 1):
        response = requests.get(
            f"{API_URL}/{path}",
            headers={"Authorization": f"Bearer {token}"},
            params=params,
            timeout=REQUEST_TIMEOUT,
        )
        if response.status_code == 200:
            return response.json()
        if response.status_code != 429:
            break

        wait = _retry_after(response)
        # A used-up quota is not a short-term rate limit, so retrying does not help
        if _error_reason(response) == "QUOTA_EXCEEDED":
            raise SpotifyApiError(f"Spotify API quota exceeded. Try again in {wait} seconds.")
        if attempt == MAX_RETRIES or wait > MAX_RETRY_WAIT:
            raise SpotifyApiError(f"Spotify rate limit reached. Try again in {wait} seconds.")
        logger.warning("Spotify rate limit reached. Retrying in %s seconds.", wait)
        time.sleep(wait)

    raise SpotifyApiError(f"Spotify request for {path} failed (HTTP {response.status_code}): {response.text[:200]}")


def _retry_after(response):
    try:
        return max(int(response.headers.get("Retry-After", 1)), 1)
    except ValueError:
        return 1


def _error_reason(response):
    try:
        return response.json()["error"]["reason"]
    except (ValueError, KeyError, TypeError):
        return None
