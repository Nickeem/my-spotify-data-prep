'''Authorizes the app with Spotify and stores the tokens in Vault. Needed every 6 months.'''
import argparse
import socket
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlsplit

from Config import Config
from SpotifyAuth import SpotifyAuth, SpotifyAuthError
from VaultConfig import VaultConfig

LOGIN_TIMEOUT = 300  # seconds to wait for the browser redirect


def wait_for_redirect(redirect_uri):
    '''Listens on the loopback redirect URI and returns the query string Spotify sends back.'''
    target = urlsplit(redirect_uri)
    result = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            request = urlsplit(self.path)
            if request.path != (target.path or '/'):
                self.send_error(404)
                return
            result['query'] = request.query
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain')
            self.end_headers()
            self.wfile.write(b'Done. You can close this tab and return to the terminal.')

        def log_message(self, *args):
            pass  # The default log would print the authorization code

    class Server(HTTPServer):
        address_family = socket.AF_INET6 if ':' in target.hostname else socket.AF_INET

    with Server((target.hostname, target.port), Handler) as server:
        server.timeout = LOGIN_TIMEOUT
        server.handle_timeout = lambda: result.setdefault('timed_out', True)
        while not result:
            server.handle_request()

    if 'query' not in result:
        raise SpotifyAuthError("Timed out waiting for the Spotify login.")
    return result['query']


def read_code(query, state):
    params = parse_qs(query)
    if params.get('state') != [state]:
        raise SpotifyAuthError("The login response does not match this request. Run the login again.")
    if 'code' not in params:
        error = params.get('error', ['no code returned'])[0]
        hint = ''
        if error == 'server_error':
            hint = (" This error comes from Spotify. Try again, then check in the Spotify dashboard that the app is "
                    "active, its owner has Premium, and your account is allowed to use it.")
        raise SpotifyAuthError(f"Spotify login failed: {error}.{hint}")
    return params['code'][0]


def login(auth):
    if not auth.redirect_uri:
        raise SpotifyAuthError("spotify_redirect_uri must be set in Vault.")
    target = urlsplit(auth.redirect_uri)
    if target.hostname == 'localhost':
        raise SpotifyAuthError("Spotify no longer allows 'localhost'. Use http://127.0.0.1:<port>/callback "
                               "in both the Spotify dashboard and Vault.")

    state = auth.create_state()
    url = auth.get_authorize_url(state)
    print(f"Open this URL to authorize the app:\n\n{url}\n")
    webbrowser.open(url)

    if target.scheme == 'http' and target.hostname in ('127.0.0.1', '::1') and target.port:
        query = wait_for_redirect(auth.redirect_uri)
    else:
        redirected = input("After approving, paste the full URL you were redirected to: ")
        query = urlsplit(redirected.strip()).query

    auth.exchange_code(read_code(query, state))


def main():
    parser = argparse.ArgumentParser(description='Authorize this app with Spotify')
    parser.add_argument('--config', type=str, default='config.ini', help='Path to config file')
    args = parser.parse_args()

    config = Config(args.config)
    vault = VaultConfig(
        config.get_config_value('Vault', 'vault_url'),
        config.get_config_value('Vault', 'vault_token'),
        config.get_verify_tls(),
    )
    auth = SpotifyAuth(
        vault,
        config.get_config_value('Vault', 'vault_spotify_api_path'),
        config.get_config_value('Vault', 'mount_point'),
    )
    try:
        login(auth)
    except SpotifyAuthError as error:
        raise SystemExit(f"Error: {error}") from None
    print("Spotify authorization saved to Vault. It lasts 6 months.")


if __name__ == '__main__':
    main()
