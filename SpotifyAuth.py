'''Gets, refreshes and stores the Spotify tokens.'''
import logging
import secrets
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import requests

AUTHORIZE_URL = "https://accounts.spotify.com/authorize"
TOKEN_URL = "https://accounts.spotify.com/api/token"
SCOPES = "user-top-read"
REQUEST_TIMEOUT = 30  # seconds

# Spotify refresh tokens stop working 180 days after the user authorizes the app.
# Refreshing the access token does not extend this.
REFRESH_TOKEN_LIFETIME = timedelta(days=180)
REAUTHORIZE_WARNING = timedelta(days=14)

LOGIN_HINT = "Run 'python SpotifyLogin.py' to authorize the app again."

logger = logging.getLogger(__name__)


class SpotifyAuthError(Exception):
    pass


class SpotifyAuth:
    '''Gets Spotify tokens and stores them in Vault.'''

    def __init__(self, vault, secret_path, mount_point):
        self.vault = vault
        self.secret_path = secret_path
        self.mount_point = mount_point
        self.client_id = self._get('spotify_client_id')
        self.client_secret = self._get('spotify_client_secret')
        self.redirect_uri = self._get('spotify_redirect_uri')

        if not self.client_id or not self.client_secret:
            raise SpotifyAuthError("spotify_client_id and spotify_client_secret must be set in Vault.")

    def _get(self, key):
        return self.vault.get_secret(self.secret_path, key, self.mount_point, default=None)

    def _save(self, values):
        self.vault.update_secrets(self.secret_path, values, self.mount_point)

    def get_authorize_url(self, state):
        return AUTHORIZE_URL + "?" + urlencode({
            "client_id": self.client_id,
            "response_type": "code",
            "redirect_uri": self.redirect_uri,
            "scope": SCOPES,
            "state": state,
        })

    @staticmethod
    def create_state():
        return secrets.token_hex(16)

    def exchange_code(self, code):
        '''Exchanges a single-use authorization code for tokens and stores them.'''
        now = datetime.now(UTC)
        tokens = self._request_token({
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": self.redirect_uri,
        })
        if not tokens.get("refresh_token"):
            raise SpotifyAuthError("Spotify did not return a refresh token.")
        self._save_tokens(tokens, {'spotify_authorized_at': now.isoformat()})

    def get_access_token(self):
        '''Returns the stored access token, refreshing it first if it has expired.'''
        self._warn_if_authorization_expiring()

        access_token = self._get('spotify_access_token')
        expiration = self._get('spotify_access_token_expiration')
        # Refresh a minute early so the token does not expire mid-run
        cutoff = datetime.now(UTC) + timedelta(minutes=1)
        if access_token and expiration and datetime.fromisoformat(expiration) > cutoff:
            return access_token

        return self.refresh_access_token()

    def refresh_access_token(self):
        refresh_token = self._get('spotify_refresh_token')
        if not refresh_token:
            raise SpotifyAuthError(f"No Spotify refresh token is stored. {LOGIN_HINT}")

        tokens = self._request_token({
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
        })
        self._save_tokens(tokens)
        return tokens["access_token"]

    def _save_tokens(self, tokens, extra=None):
        expiration = datetime.now(UTC) + timedelta(seconds=tokens["expires_in"])
        values = {
            'spotify_access_token': tokens["access_token"],
            'spotify_access_token_expiration': expiration.isoformat(),
        }
        # Spotify only sometimes sends a new refresh token. If it does not, the stored one stays valid.
        if tokens.get("refresh_token"):
            values['spotify_refresh_token'] = tokens["refresh_token"]
        values.update(extra or {})
        self._save(values)

    def _request_token(self, data):
        response = requests.post(
            TOKEN_URL,
            data=data,
            auth=(self.client_id, self.client_secret),
            timeout=REQUEST_TIMEOUT,
        )
        if response.status_code == 200:
            return response.json()

        try:
            error = response.json().get("error")
        except ValueError:
            error = None

        if error == "invalid_grant":
            if data["grant_type"] == "refresh_token":
                # Expired or revoked. Retrying cannot work, so discard the stored tokens.
                self._save({
                    'spotify_access_token': '',
                    'spotify_refresh_token': '',
                    'spotify_access_token_expiration': '',
                })
                raise SpotifyAuthError(f"The Spotify refresh token has expired or been revoked. {LOGIN_HINT}")
            raise SpotifyAuthError(f"Spotify rejected the authorization code. {LOGIN_HINT}")
        if error == "invalid_client":
            raise SpotifyAuthError("Spotify rejected the client ID or client secret. Check the values in Vault.")
        raise SpotifyAuthError(
            f"Spotify token request failed (HTTP {response.status_code}, error: {error}). Try again later.")

    def _warn_if_authorization_expiring(self):
        authorized_at = self._get('spotify_authorized_at')
        if not authorized_at:
            return
        expires = datetime.fromisoformat(authorized_at) + REFRESH_TOKEN_LIFETIME
        if expires - datetime.now(UTC) < REAUTHORIZE_WARNING:
            logger.warning("Spotify authorization expires on %s. %s", expires.date(), LOGIN_HINT)
