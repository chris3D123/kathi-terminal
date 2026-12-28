"""Check a suspicious email or link. Fully offline: nothing is opened or sent."""
import email
import hashlib
import re
from email import policy
from email.header import decode_header, make_header
from email.utils import parseaddr
from html.parser import HTMLParser
from pathlib import PurePosixPath
from urllib.parse import parse_qsl, urlsplit

from kathi import ui
from kathi.errors import KathiError
from kathi.targets import as_ip, defang, refang

DESCRIPTION = 'email header and link analysis'

MAX_EMAIL = 10_000_000
RISKY_FILES = {'.exe', '.scr', '.js', '.jse', '.vbs', '.wsf', '.hta', '.bat', '.cmd', '.ps1',
               '.msi', '.jar', '.iso', '.img', '.lnk', '.one', '.docm', '.xlsm', '.pptm',
               '.html', '.htm', '.svg', '.zip', '.rar', '.7z'}
FILE_ENDINGS = {'.pdf', '.docx', '.xlsx', '.png', '.jpg', '.jpeg', '.txt', '.html'}
SHORTENERS = {'bit.ly', 'tinyurl.com', 't.co', 'goo.gl', 'ow.ly', 'is.gd', 'buff.ly',
              'rebrand.ly', 'cutt.ly', 'shorturl.at', 'rb.gy', 'tiny.cc', 'lnkd.in'}


def decoded(value):
    """Turns =?utf-8?...?= headers back into readable text."""
    try:
        return str(make_header(decode_header(str(value))))
    except (LookupError, ValueError, UnicodeError):
        return str(value)


def domain_of(address):
    return address.rpartition('@')[2].lower().strip('>') if '@' in address else ''


def related(a, b):
    """True when one domain is the other or a subdomain of it."""
    return a == b or a.endswith('.' + b) or b.endswith('.' + a)


def host_of(url):
    try:
        return (urlsplit(url).hostname or '').lower()
    except ValueError:
        return ''


class _Links(HTMLParser):
    """Collects (address, visible text) for every link in an HTML email."""

    def __init__(self):
        super().__init__()
        self.found, self._href, self._text = [], None, []

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.finish()
            self._href, self._text = dict(attrs).get('href'), []

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag == 'a':
            self.finish()

    def finish(self):
        if self._href:
            self.found.append((self._href.strip(), ''.join(self._text).strip()))
        self._href = None


def read_body(message):
    """Returns (links as {address: visible text}, attachments)."""
    links, attachments = {}, []
    for part in message.walk():
        if part.is_multipart():
            continue
        payload = part.get_payload(decode=True) or b''
        name = part.get_filename()
        if name or part.get_content_disposition() == 'attachment':
            attachments.append((decoded(name or 'unnamed'), part.get_content_type(), payload))
            continue
        kind = part.get_content_type()
        if kind not in ('text/plain', 'text/html'):
            continue
        try:
            text = payload.decode(part.get_content_charset() or 'utf-8', 'replace')
        except LookupError:
            text = payload.decode('utf-8', 'replace')
        if kind == 'text/html':
            parser = _Links()
            parser.feed(text)
            parser.close()
            parser.finish()
            for address, label in parser.found:
                if address.lower().startswith(('http://', 'https://')):
                    links[address] = links.get(address) or label
        else:
            for address in re.findall(r'https?://[^\s"\'<>]+', text):
                links.setdefault(address.rstrip('.,);]'), '')
    return links, attachments


def analyse_email(data):
    """Everything worth knowing about a raw .eml, plus warning signs."""
    message = email.message_from_bytes(data, policy=policy.compat32)
    header = lambda name: decoded(message.get(name, ''))
    warnings = []

    display, sender = parseaddr(str(message.get('From', '')))
    display = decoded(display)
    sender_domain = domain_of(sender)
    if not sender_domain:
        warnings.append('no readable sender address')
    for name in ('Reply-To', 'Return-Path'):
        other = domain_of(parseaddr(str(message.get(name, '')))[1])
        if other and sender_domain and not related(other, sender_domain):
            warnings.append(f'{name} goes to a different domain: {defang(other)}')
    shown = re.search(r'[\w.+-]+@([\w.-]+\.\w+)', display)
    if shown and sender_domain and not related(shown.group(1).lower(), sender_domain):
        warnings.append('the sender name shows a different address than the real one')
    if 'xn--' in sender_domain or not sender_domain.isascii():
        warnings.append('sender domain uses international characters (look-alike risk)')

    # the first one was added last, by the server closest to the reader
    results = str(message.get('Authentication-Results', ''))
    checks = {}
    for name in ('spf', 'dkim', 'dmarc'):
        match = re.search(rf'\b{name}=(\w+)', results, re.IGNORECASE)
        checks[name] = match.group(1).lower() if match else 'not recorded'
        if checks[name] in ('fail', 'softfail', 'permerror'):
            warnings.append(f'{name.upper()} check: {checks[name]}')

    route = []
    for hop in reversed(message.get_all('Received', [])):
        hop = ' '.join(str(hop).split())
        origin = re.search(r'\bfrom\s+(\S+)', hop)
        addresses = [a for a in re.findall(r'(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])', hop)
                     if as_ip(a)]
        route.append((origin.group(1) if origin else '?', addresses))

    links, attachments = read_body(message)
    for address, label in links.items():
        written = re.match(r'(?:https?://)?((?:[\w-]+\.)+[a-zA-Z]{2,})(?:[/?:]\S*)?$', label)
        actual = host_of(address)
        if (written and actual and not related(written.group(1).lower(), actual)
                and PurePosixPath(written.group(1).lower()).suffix not in FILE_ENDINGS):
            warnings.append(f'a link reads {defang(written.group(1))} '
                            f'but goes to {defang(actual)}')
    for name, _, _ in attachments:
        if PurePosixPath(name.lower()).suffix in RISKY_FILES:
            warnings.append(f'risky attachment type: {name}')

    return {
        'headers': [(n, header(n)) for n in
                    ('From', 'Reply-To', 'Return-Path', 'To', 'Subject', 'Date', 'Message-ID')
                    if message.get(n)],
        'checks': checks, 'route': route, 'links': links,
        'attachments': attachments, 'warnings': warnings,
    }


def link_warnings(url):
    """Returns (facts about the link, warning signs)."""
    url = refang(url.strip())
    if re.match(r'(javascript|data|vbscript|file):', url, re.IGNORECASE):
        return [], ['this is not a web link, it runs or opens content directly']
    typed_scheme = '://' in url
    try:
        parts = urlsplit(url if typed_scheme else 'https://' + url)
        host, port = parts.hostname or '', parts.port
        ascii_host = host.encode('idna').decode('ascii')
    except (ValueError, UnicodeError):
        raise KathiError('that link is malformed') from None
    if not host:
        raise KathiError('that link has no host name')

    warnings = []
    if typed_scheme and parts.scheme == 'http':
        warnings.append('not encrypted (http)')
    if '@' in parts.netloc:
        warnings.append('has an "@": the real site is what comes AFTER it')
    if as_ip(host):
        warnings.append('goes to a bare IP address instead of a name')
    if ascii_host.startswith('xn--') or '.xn--' in ascii_host:
        warnings.append(f'international characters, can imitate another site ({ascii_host})')
    if not as_ip(host) and host.count('.') >= 4:
        warnings.append('very many subdomains, read the END of the name')
    if host in SHORTENERS:
        warnings.append('link shortener, the real destination is hidden')
    if port not in (None, 80, 443):
        warnings.append(f'unusual port {port}')
    if PurePosixPath(parts.path.lower()).suffix in RISKY_FILES - {'.html', '.htm'}:
        warnings.append('downloads a risky file type')
    query = parse_qsl(parts.query)
    if any(re.match(r'https?://', value) for _, value in query):
        warnings.append('carries a second link, it may redirect you elsewhere')
    if len(url) > 150:
        warnings.append('unusually long')

    facts = [('host', defang(host))]
    if port:
        facts.append(('port', port))
    if parts.path.strip('/'):
        facts.append(('path', parts.path))
    facts += [(f'? {name}', defang(value)) for name, value in query[:20]]
    return facts, warnings


def show_warnings(warnings):
    print()
    if not warnings:
        ui.info('No obvious warning signs. That does not prove it is safe.')
        return
    ui.heading(f'warning signs ({len(warnings)})')
    for warning in warnings:
        ui.warn(f'  ! {warning}')


def register(kathi):
    @kathi.command('tk email', usage='tk email <file.eml>', min_args=1, files=True,
                   record=True, summary='check a suspicious email')
    def mail(term, args):
        path = term.files.file(args[0])
        if path.suffix.lower() == '.msg':
            raise KathiError('Outlook .msg files are not supported, save the email as .eml')
        if path.stat().st_size > MAX_EMAIL:
            raise KathiError('that email is too large (10 MB limit)')
        result = analyse_email(path.read_bytes())
        ui.heading(f'email: {path.name}')
        for name, value in result['headers']:
            ui.field(name.lower(), value)
        print()
        ui.heading('sender checks (as recorded in the email)')
        for name, value in result['checks'].items():
            ui.field(name.upper(), value)
        if result['route']:
            print()
            ui.heading('route, oldest first')
            for number, (origin, addresses) in enumerate(result['route'], 1):
                ui.field(f'hop {number}', f'{defang(origin)}  {", ".join(map(defang, addresses))}')
        if result['links']:
            print()
            ui.heading(f'links ({len(result["links"])}), defanged')
            for address in list(result['links'])[:50]:
                ui.item(defang(address))
        if result['attachments']:
            print()
            ui.heading(f'attachments ({len(result["attachments"])})')
            for name, kind, payload in result['attachments']:
                ui.field(name, f'{kind}, {len(payload):,} bytes')
                ui.field('  sha256', hashlib.sha256(payload).hexdigest())
        show_warnings(result['warnings'])

    @kathi.command('tk url', usage='tk url <link>', min_args=1, raw=True, record=True,
                   summary='spot tricks in a link without opening it')
    def url(term, args):
        facts, warnings = link_warnings(args[0].strip('"'))
        ui.heading('link check')
        for label, value in facts:
            ui.field(label, value)
        show_warnings(warnings)
