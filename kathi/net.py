"""Small network helpers shared by plugins (standard library only)."""
import json
import socket
import ssl
import urllib.error
import urllib.request

from . import VERSION
from .errors import KathiError, NotFound

USER_AGENT = f'KATHI-terminal/{VERSION}'
MAX_BYTES = 8_000_000


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Net:
    timeout = 20

    def get_json(self, url, headers=None):
        """Fetches JSON. Pass headers for anything secret, such as an API key."""
        if not url.startswith(('https://', 'http://')):
            raise KathiError('only http and https addresses are allowed')
        sent = {'User-Agent': USER_AGENT, 'Accept': 'application/json', **(headers or {})}
        request = urllib.request.Request(url, headers=sent)
        host = request.host
        # a key must never be forwarded to another server, so no redirects then
        opener = urllib.request.build_opener(*([_NoRedirect] if headers else []))
        try:
            with opener.open(request, timeout=self.timeout) as response:
                data = response.read(MAX_BYTES + 1)
        except urllib.error.HTTPError as err:
            err.close()
            if err.code == 404:
                raise NotFound(f'{host}: nothing found') from None
            if err.code in (401, 403) and headers:
                raise KathiError(f'{host} rejected your API key') from None
            if err.code == 429:
                raise KathiError(f'{host}: rate limit reached, wait a minute') from None
            raise KathiError(f'{host} answered {err.code}, try again later') from None
        except (OSError, ValueError) as err:
            # the text of a ValueError can contain a header, so never show it
            reason = 'bad request' if isinstance(err, ValueError) else getattr(err, 'reason', err)
            raise KathiError(f'could not reach {host}: {reason}') from None
        if len(data) > MAX_BYTES:
            raise KathiError(f'{host}: answer too large')
        try:
            return json.loads(data)
        except ValueError:
            raise KathiError(f'{host}: did not answer with JSON') from None

    def head(self, url):
        """One request, redirects not followed. Returns (status, headers)."""
        opener = urllib.request.build_opener(_NoRedirect)
        for method in ('HEAD', 'GET'):
            request = urllib.request.Request(url, method=method,
                                             headers={'User-Agent': USER_AGENT})
            try:
                with opener.open(request, timeout=self.timeout) as response:
                    return response.status, dict(response.headers.items())
            except urllib.error.HTTPError as err:
                if err.code == 405 and method == 'HEAD':
                    continue
                return err.code, dict(err.headers.items())
            except (OSError, ValueError) as err:
                raise KathiError(f'request failed: {getattr(err, "reason", err)}') from None

    def certificate(self, host, port=443):
        context = ssl.create_default_context()
        try:
            with socket.create_connection((host, port), timeout=self.timeout) as raw:
                with context.wrap_socket(raw, server_hostname=host) as secure:
                    return secure.version(), secure.getpeercert()
        except ssl.SSLCertVerificationError as err:
            raise KathiError(f'certificate is NOT valid: {err.verify_message}') from None
        except (OSError, ValueError) as err:
            raise KathiError(f'TLS connection failed: {err}') from None
