"""Lookups for domains, IP addresses and websites."""
from urllib.parse import quote, urlsplit

from kathi import ui
from kathi.errors import KathiError
from kathi.targets import (HOSTNAME, RECORD_TYPES, as_ip, clean_host, public_ip,
                           query_dns, refang)

DESCRIPTION = 'DNS, registration, certificates, web headers'

SECURITY_HEADERS = ('strict-transport-security', 'content-security-policy',
                    'x-content-type-options', 'x-frame-options', 'referrer-policy')
MAX_NAMES = 200


def registrar_of(data):
    for entity in data.get('entities', []):
        if 'registrar' in entity.get('roles', []):
            for entry in (entity.get('vcardArray') or [None, []])[1]:
                if entry[0] == 'fn':
                    return entry[3]
    return 'not listed'


def register(kathi):
    @kathi.check('dns.google')
    def check_dns(term):
        if not query_dns(term.net, 'example.com', 'NS'):
            raise KathiError('answered, but without records')

    @kathi.check('rdap.org')
    def check_rdap(term):
        if 'events' not in term.net.get_json('https://rdap.org/domain/example.com'):
            raise KathiError('the answer has a different shape than expected')

    @kathi.check('crt.sh')
    def check_certs(term):
        if not isinstance(term.net.get_json('https://crt.sh/?q=example.com&output=json'), list):
            raise KathiError('the answer has a different shape than expected')

    @kathi.command('nt dns', usage='nt dns <domain> [type]', min_args=1, contact='passive',
                   record=True, summary='DNS records and mail protection')
    def dns(term, args):
        host = clean_host(args[0])
        types = [args[1].upper()] if len(args) > 1 else ['A', 'AAAA', 'CNAME', 'MX', 'NS', 'TXT']
        if any(t not in RECORD_TYPES for t in types):
            raise KathiError(f'record types: {", ".join(RECORD_TYPES)}')
        ui.heading(f'DNS for {host}')
        results = {t: query_dns(term.net, host, t) for t in types}
        for record, values in results.items():
            for value in values:
                ui.field(record, value)
        if not any(results.values()):
            ui.info('no records of that type')
        if len(args) == 1:
            spf = any('v=spf1' in v for v in results['TXT'])
            try:
                dmarc = any('v=DMARC1' in v for v in query_dns(term.net, f'_dmarc.{host}', 'TXT'))
            except KathiError as err:
                if 'NXDOMAIN' not in str(err):
                    raise
                dmarc = False
            ui.field('SPF', 'present' if spf else 'missing')
            ui.field('DMARC', 'present' if dmarc else 'missing')

    @kathi.command('nt rdap', aliases=('nt whois',), usage='nt rdap <domain or ip>', min_args=1,
                   contact='passive', record=True, summary='registration and network owner')
    def rdap(term, args):
        address = as_ip(args[0])
        if address:
            public_ip(address)
            data = term.net.get_json(f'https://rdap.org/ip/{address}')
            ui.heading(f'Network for {address}')
            ui.field('name', data.get('name', 'not listed'))
            ui.field('range', f'{data.get("startAddress", "?")} - {data.get("endAddress", "?")}')
            ui.field('country', data.get('country', 'not listed'))
            ui.field('type', data.get('type', 'not listed'))
            return
        host = clean_host(args[0])
        data = term.net.get_json(f'https://rdap.org/domain/{quote(host)}')
        ui.heading(f'Registration for {host}')
        ui.field('registrar', registrar_of(data))
        for event in data.get('events', []):
            action = event.get('eventAction', '')
            if action in ('registration', 'expiration', 'last changed'):
                ui.field(action, event.get('eventDate', '?'))
        ui.field('status', ', '.join(data.get('status', [])) or 'not listed')
        for server in data.get('nameservers', []):
            ui.field('nameserver', str(server.get('ldhName', '')).lower())

    @kathi.command('nt certs', usage='nt certs <domain>', min_args=1, contact='passive',
                   record=True, summary='subdomains from certificate logs')
    def certs(term, args):
        host = clean_host(args[0])
        data = term.net.get_json(f'https://crt.sh/?q={quote("%." + host)}&output=json')
        names = set()
        for entry in data:
            for name in str(entry.get('name_value', '')).lower().split('\n'):
                name = name.removeprefix('*.')
                if (name == host or name.endswith('.' + host)) and HOSTNAME.match(name):
                    names.add(name)
        ui.heading(f'{len(names)} names in certificate logs for {host}')
        for name in sorted(names)[:MAX_NAMES]:
            ui.item(name)
        if len(names) > MAX_NAMES:
            ui.warn(f'showing the first {MAX_NAMES}')

    @kathi.command('nt headers', usage='nt headers <url>', min_args=1, contact='active',
                   record=True, summary='web server headers and security check')
    def headers(term, args):
        url = refang(args[0])
        if '://' not in url:
            url = 'https://' + url
        if urlsplit(url).scheme not in ('http', 'https'):
            raise KathiError('only http and https addresses are allowed')
        status, found = term.net.head(url)
        ui.heading(f'{url} answered {status}')
        for name, value in found.items():
            if name.lower() != 'set-cookie':
                ui.field(name, value)
        present = {n.lower() for n in found}
        print()
        ui.heading('security headers')
        for name in SECURITY_HEADERS:
            ui.field('present' if name in present else 'missing', name)

    @kathi.command('nt tls', usage='nt tls <host> [port]', min_args=1, contact='active',
                   record=True, summary='inspect a TLS certificate')
    def tls(term, args):
        address = as_ip(args[0])
        host = str(address) if address else clean_host(args[0])
        try:
            port = int(args[1]) if len(args) > 1 else 443
        except ValueError:
            raise KathiError('port must be a number') from None
        if not 0 < port < 65536:
            raise KathiError('port must be between 1 and 65535')
        protocol, cert = term.net.certificate(host, port)

        def flat(name):
            return dict(pair[0] for pair in cert.get(name, ()))

        ui.heading(f'certificate of {host}:{port}')
        ui.field('protocol', protocol)
        ui.field('issued to', flat('subject').get('commonName', 'not listed'))
        ui.field('issued by', flat('issuer').get('organizationName', 'not listed'))
        ui.field('valid from', cert.get('notBefore', '?'))
        ui.field('valid until', cert.get('notAfter', '?'))
        for kind, value in cert.get('subjectAltName', ())[:50]:
            ui.field('also covers', value)
