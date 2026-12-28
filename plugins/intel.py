"""What outside databases already know. None of these touch the target.

Shodan InternetDB needs no key. VirusTotal needs a free one:
    cs key set virustotal
Both free services are for non-commercial use only.
"""
import re
from datetime import datetime, timezone
from urllib.parse import quote

from kathi import ui
from kathi.errors import KathiError, NotFound
from kathi.storage import sha256_of
from kathi.targets import as_ip, clean_host, public_ip, query_dns, refang

DESCRIPTION = 'open ports, web history, VirusTotal reputation'

HASH = re.compile(r'[a-fA-F0-9]{32}|[a-fA-F0-9]{40}|[a-fA-F0-9]{64}')
VT = 'https://www.virustotal.com/api/v3'
ARCHIVE = 'https://web.archive.org'
NO_KEY = ('no VirusTotal key yet. Get a free one at virustotal.com, '
          'then run: cs key set virustotal')


def joined(values, limit=30):
    values = [str(v) for v in values]
    more = f' (+{len(values) - limit} more)' if len(values) > limit else ''
    return ', '.join(values[:limit]) + more if values else 'none listed'


def register(kathi):
    # ---- health checks for "si doctor" -----------------------------------

    @kathi.check('shodan internetdb')
    def check_ports(term):
        if 'ports' not in term.net.get_json('https://internetdb.shodan.io/1.1.1.1'):
            raise KathiError('the answer has a different shape than expected')

    @kathi.check('wayback machine')
    def check_archive(term):
        url = f'{ARCHIVE}/cdx/search/cdx?url=example.com&output=json&limit=1'
        if not isinstance(term.net.get_json(url), list):
            raise KathiError('the answer has a different shape than expected')

    @kathi.check('virustotal')
    def check_virustotal(term):
        key = term.keys.get('virustotal')
        if not key:
            return 'skipped, no key'
        answer = term.net.get_json(f'{VT}/domains/example.com', headers={'x-apikey': key})
        if 'attributes' not in answer.get('data', {}):
            raise KathiError('the answer has a different shape than expected')

    # ---- commands ---------------------------------------------------------

    @kathi.command('nt ports', usage='nt ports <ip or domain>', min_args=1, contact='passive',
                   record=True, summary='open ports and possible CVEs (Shodan)')
    def ports(term, args):
        address = as_ip(args[0])
        if address:
            addresses = [public_ip(address)]
        else:
            host = clean_host(args[0])
            found = [as_ip(a) for a in query_dns(term.net, host, 'A')]
            addresses = [a for a in found if a and a.is_global][:3]
            if not addresses:
                raise KathiError(f'{host} has no public IPv4 address')
        for address in addresses:
            ui.heading(f'Shodan InternetDB for {address}')
            try:
                data = term.net.get_json(f'https://internetdb.shodan.io/{address}')
            except NotFound:
                ui.info('nothing known about this address')
                continue
            ui.field('open ports', joined(data.get('ports', [])))
            ui.field('hostnames', joined(data.get('hostnames', [])))
            ui.field('tags', joined(data.get('tags', [])))
            ui.field('software', joined(data.get('cpes', [])))
            ui.field('possible CVEs', joined(data.get('vulns', [])))
        ui.info('Updated weekly. CVEs are guesses from version numbers, verify them.')

    @kathi.command('nt wayback', usage='nt wayback <domain or url>', min_args=1,
                   contact='passive', record=True, summary='how long a site has existed')
    def wayback(term, args):
        target = refang(args[0]).split('://')[-1].rstrip('/')
        host, slash, path = target.partition('/')
        target = clean_host(host) + slash + path
        rows = term.net.get_json(
            f'{ARCHIVE}/cdx/search/cdx?url={quote(target, safe="")}&output=json'
            '&fl=timestamp,original,statuscode&collapse=timestamp:4&limit=100')
        ui.heading(f'Web Archive history of {target}')
        captures = [r for r in rows[1:] if len(r) == 3 and str(r[0]).isdigit()]
        if not captures:
            ui.info('never archived')
            return
        first = captures[0][0]
        ui.field('first seen', f'{first[:4]}-{first[4:6]}-{first[6:8]}')
        ui.info('first capture of each year:')
        for stamp, original, status in captures:
            ui.field(f'{stamp[:4]} ({status})', f'{ARCHIVE}/web/{stamp}/{original}')

    @kathi.command('nt vt', usage='nt vt <file, hash, domain or ip>', min_args=1,
                   contact='passive', record=True, files=True,
                   summary='VirusTotal reputation (needs key)')
    def virustotal(term, args):
        key = term.keys.get('virustotal')
        if not key:
            raise KathiError(NO_KEY)
        value, local = args[0], None
        try:
            candidate = term.files.resolve(value)
            local = candidate if candidate.is_file() else None
        except (KathiError, OSError, ValueError):
            pass
        if local:
            kind, ident = 'files', sha256_of(local)
        elif HASH.fullmatch(value):
            kind, ident = 'files', value.lower()
        elif address := as_ip(value):
            kind, ident = 'ip_addresses', str(public_ip(address))
        else:
            kind, ident = 'domains', clean_host(value)

        ui.heading(f'VirusTotal: {value}')
        if local:
            ui.info(f'only the SHA-256 is sent, never the file: {ident}')
        try:
            answer = term.net.get_json(f'{VT}/{kind}/{ident}', headers={'x-apikey': key})
        except NotFound:
            ui.warn('VirusTotal has never seen it. That does not make it safe.')
            return
        data = answer.get('data', {}).get('attributes', {})
        stats = data.get('last_analysis_stats', {})
        bad, odd = stats.get('malicious', 0), stats.get('suspicious', 0)
        total = sum(stats.get(k, 0) for k in ('malicious', 'suspicious', 'harmless', 'undetected'))
        ui.field('flagged by', f'{bad} malicious, {odd} suspicious, of {total} engines')
        for label, name in (('reputation', 'reputation'), ('type', 'type_description'),
                            ('known as', 'meaningful_name'), ('size', 'size')):
            if data.get(name) is not None:
                ui.field(label, data[name])
        if data.get('last_analysis_date'):
            when = datetime.fromtimestamp(data['last_analysis_date'], timezone.utc)
            ui.field('last analysed', when.strftime('%Y-%m-%d %H:%M UTC'))
        if not bad and not odd:
            ui.info('No detections does not prove it is safe.')
