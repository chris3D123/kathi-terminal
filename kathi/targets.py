"""Cleaning up the things you investigate: domains, IP addresses and links."""
import ipaddress
import re
from urllib.parse import quote, urlsplit

from .errors import KathiError

HOSTNAME = re.compile(r'^(?=.{4,253}$)([a-z0-9_]([a-z0-9_-]{0,61}[a-z0-9_])?\.)+[a-z][a-z0-9-]{1,62}$')
RECORD_TYPES = {'A': 1, 'NS': 2, 'CNAME': 5, 'SOA': 6, 'MX': 15, 'TXT': 16, 'AAAA': 28, 'CAA': 257}


def refang(text):
    text = re.sub(r'hxxp', 'http', text, flags=re.IGNORECASE)
    return text.replace('[.]', '.').replace('[@]', '@').replace('[:]', ':')


def defang(text):
    """Makes links unclickable so they are safe to paste into reports."""
    text = re.sub(r'\bhttp(s?)://', r'hxxp\1[:]//', text, flags=re.IGNORECASE)
    text = text.replace('@', '[@]')
    return re.sub(r'(?<=[A-Za-z0-9])\.(?=[A-Za-z0-9])', '[.]', text)


def clean_host(text):
    """Accepts example.com, https://example.com/page or example[.]com."""
    try:
        text = refang(text.strip())
        if '://' in text:
            text = urlsplit(text).hostname or ''
        text = text.split('/')[0].rstrip('.').lower().encode('idna').decode('ascii')
    except (ValueError, UnicodeError):
        raise KathiError('that is not a valid domain') from None
    if not HOSTNAME.match(text):
        raise KathiError('that is not a valid domain')
    return text


def as_ip(text):
    """An address object, or None if the text is not an IP address."""
    try:
        return ipaddress.ip_address(refang(text.strip()))
    except ValueError:
        return None


def public_ip(address):
    """Internal addresses are never sent to outside services."""
    if not address.is_global:
        raise KathiError(f'{address} is a private or reserved address, not sending it anywhere')
    return address


def query_dns(net, name, record):
    data = net.get_json(f'https://dns.google/resolve?name={quote(name)}&type={record}')
    if data.get('Status') == 3:
        raise KathiError(f'{name} does not exist (NXDOMAIN)')
    if data.get('Status') != 0:
        raise KathiError(f'DNS lookup for {name} failed (status {data.get("Status")})')
    wanted = RECORD_TYPES[record]
    return [a['data'] for a in data.get('Answer', []) if a.get('type') == wanted]
