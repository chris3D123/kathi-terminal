"""Offline tools. Nothing here touches the network."""
import base64
import hashlib
import ipaddress
import re
from datetime import datetime
from urllib.parse import quote, unquote

from kathi import ui
from kathi.errors import KathiError, UsageError
from kathi.targets import defang, refang

DESCRIPTION = 'hashes, file facts, IOC extraction, encoding'

MAX_TEXT = 2_000_000
NOT_DOMAINS = {'txt', 'py', 'exe', 'dll', 'png', 'jpg', 'jpeg', 'gif', 'json',
               'log', 'pdf', 'docx', 'html', 'php', 'js', 'ase', 'kathi'}
MAGIC = (
    (0, b'\x89PNG', 'PNG image'), (0, b'\xff\xd8\xff', 'JPEG image'),
    (0, b'GIF8', 'GIF image'), (0, b'%PDF', 'PDF document'),
    (0, b'PK\x03\x04', 'ZIP archive (or docx, xlsx, jar)'), (0, b'\x1f\x8b', 'gzip data'),
    (0, b'7z\xbc\xaf', '7-Zip archive'), (0, b'Rar!', 'RAR archive'),
    (0, b'\x7fELF', 'Linux program'), (0, b'MZ', 'Windows program'),
    (4, b'\xe0\xa5', 'Aseprite sprite'),
)


def find_iocs(text):
    text = refang(text)
    found = {}
    found['url'] = {u.rstrip('.,);]') for u in re.findall(r'https?://[^\s"\'<>]+', text)}
    found['email'] = set(re.findall(r'\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b', text))
    addresses = set()
    for candidate in re.findall(r'(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?!\.?\d)', text):
        try:
            addresses.add(str(ipaddress.IPv4Address(candidate)))
        except ValueError:
            pass
    found['ipv4'] = addresses
    found['domain'] = {
        d.lower() for d in re.findall(r'\b(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,24}\b', text)
        if d.rsplit('.', 1)[1].lower() not in NOT_DOMAINS}
    for name, length in (('md5', 32), ('sha1', 40), ('sha256', 64)):
        found[name] = {h.lower() for h in re.findall(rf'\b[A-Fa-f0-9]{{{length}}}\b', text)}
    return {kind: sorted(values) for kind, values in found.items() if values}


def convert(kind, text, decode):
    try:
        if kind == 'b64':
            if not decode:
                return base64.b64encode(text.encode()).decode()
            padded = text.strip() + '=' * (-len(text.strip()) % 4)
            return base64.b64decode(padded, validate=True).decode('utf-8', 'replace')
        if kind == 'hex':
            return bytes.fromhex(text).decode('utf-8', 'replace') if decode else text.encode().hex()
        if kind == 'url':
            return unquote(text) if decode else quote(text, safe='')
    except ValueError:
        raise KathiError(f'that is not valid {kind}') from None
    raise UsageError('formats: b64, hex, url')


def register(kathi):
    def text_or_file(term, value):
        """A workspace file if one has that name, otherwise the text itself."""
        try:
            path = term.files.resolve(value.strip().strip('"'))
            if path.is_file():
                with path.open('rb') as handle:
                    return handle.read(MAX_TEXT).decode('utf-8', 'replace')
        except (KathiError, OSError, ValueError):
            pass
        return value

    @kathi.command('tk hash', usage='tk hash <file>', min_args=1, files=True, record=True,
                   summary='MD5, SHA-1 and SHA-256 of a file')
    def hashes(term, args):
        path = term.files.file(args[0])
        digests = [hashlib.md5(), hashlib.sha1(), hashlib.sha256()]
        with path.open('rb') as handle:
            for chunk in iter(lambda: handle.read(65536), b''):
                for digest in digests:
                    digest.update(chunk)
        ui.heading(f'hashes of {path.name}')
        for digest in digests:
            ui.field(digest.name, digest.hexdigest())

    @kathi.command('tk meta', usage='tk meta <file>', min_args=1, files=True, record=True,
                   summary='what a file really is')
    def meta(term, args):
        path = term.files.file(args[0])
        with path.open('rb') as handle:
            start = handle.read(16)
        kind = next((label for at, sig, label in MAGIC if start[at:at + len(sig)] == sig),
                    'unknown (maybe text)')
        stats = path.stat()
        ui.heading(path.name)
        ui.field('type', kind)
        ui.field('size', f'{stats.st_size:,} bytes')
        ui.field('modified', datetime.fromtimestamp(stats.st_mtime).strftime('%Y-%m-%d %H:%M:%S'))
        ui.field('first bytes', start.hex(' '))

    @kathi.command('tk iocs', usage='tk iocs <file or text>', min_args=1, raw=True, files=True,
                   record=True, summary='pull IPs, domains, links and hashes from text')
    def iocs(term, args):
        found = find_iocs(text_or_file(term, args[0]))
        if not found:
            ui.info('nothing found')
        for kind, values in found.items():
            ui.heading(f'{kind} ({len(values)})')
            for value in values:
                ui.item(value)

    @kathi.command('tk defang', usage='tk defang <text>', min_args=1, raw=True, redirect=False,
                   summary='make links safe to share')
    def defang_(term, args):
        print(ui.safe(defang(args[0])))

    @kathi.command('tk refang', usage='tk refang <text>', min_args=1, raw=True, redirect=False,
                   summary='undo defang')
    def refang_(term, args):
        print(ui.safe(refang(args[0])))

    def coder(term, args, decode):
        parts = args[0].split(None, 1)
        if len(parts) < 2:
            raise UsageError()
        print(ui.safe(convert(parts[0].lower(), parts[1], decode), multiline=True))

    @kathi.command('tk encode', usage='tk encode <b64|hex|url> <text>', min_args=1, raw=True,
                   redirect=False, summary='encode text')
    def encode(term, args):
        coder(term, args, False)

    @kathi.command('tk decode', usage='tk decode <b64|hex|url> <text>', min_args=1, raw=True,
                   redirect=False, summary='decode text')
    def decode_(term, args):
        coder(term, args, True)
