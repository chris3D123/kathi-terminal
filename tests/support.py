"""Shared by the tests: a fake internet and a ready-made terminal."""
import contextlib
import io
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kathi.app import Terminal                     # noqa: E402
from kathi.errors import KathiError, NotFound      # noqa: E402


class FakeNet:
    """Stands in for the internet and remembers what was asked."""

    def __init__(self):
        self.asked = []

    def get_json(self, url, headers=None):
        self.asked.append((url, headers))
        if 'dns.google' in url:
            if '_dmarc' in url:
                return {'Status': 3}
            if url.endswith('type=TXT'):
                return {'Status': 0, 'Answer': [{'type': 16, 'data': 'v=spf1 -all\x1b[2J'}]}
            if url.endswith('type=A'):
                return {'Status': 0, 'Answer': [{'type': 1, 'data': '93.184.216.34'}]}
            if url.endswith('type=NS'):
                return {'Status': 0, 'Answer': [{'type': 2, 'data': 'ns1.example.com.'}]}
            return {'Status': 0}
        if 'rdap.org/ip' in url:
            return {'name': 'TEST-NET', 'startAddress': '1.1.1.0', 'endAddress': '1.1.1.255'}
        if 'rdap.org/domain' in url:
            return {'entities': [{'roles': ['registrar'],
                                  'vcardArray': ['vcard', [['fn', {}, 'text', 'Example Registrar']]]}],
                    'events': [{'eventAction': 'registration', 'eventDate': '1995-08-14'}],
                    'status': ['active'], 'nameservers': [{'ldhName': 'NS1.EXAMPLE.COM'}]}
        if 'crt.sh' in url:
            return [{'name_value': '*.example.com\nwww.example.com\nevil.test'}]
        if 'internetdb' in url:
            if url.endswith('9.9.9.9'):
                raise NotFound('internetdb.shodan.io: nothing found')
            return {'ip': '1.1.1.1', 'ports': [53, 443], 'hostnames': ['one.one.one.one'],
                    'tags': [], 'cpes': [], 'vulns': ['CVE-2000-0001']}
        if 'web.archive.org' in url:
            return [['timestamp', 'original', 'statuscode'],
                    ['19970101000000', 'http://example.com/', '200'],
                    ['20200101000000', 'https://example.com/', '301']]
        if 'virustotal' in url:
            if url.endswith('0' * 64):
                raise NotFound('virustotal: nothing found')
            return {'data': {'attributes': {
                'last_analysis_stats': {'malicious': 3, 'suspicious': 1, 'harmless': 50,
                                        'undetected': 10, 'timeout': 9},
                'reputation': -5, 'last_analysis_date': 0}}}
        raise AssertionError(url)

    def head(self, url):
        return 200, {'Server': 'test', 'X-Frame-Options': 'DENY'}

    def certificate(self, host, port):
        return 'TLSv1.3', {'subject': ((('commonName', host),),),
                           'subjectAltName': (('DNS', host),)}


class TerminalCase(unittest.TestCase):
    def setUp(self):
        for name in [n for n in os.environ if n.startswith('KATHI_KEY_')]:
            self.addCleanup(os.environ.__setitem__, name, os.environ.pop(name))
        self.temp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.temp)
        self.net = FakeNet()
        self.term = Terminal(self.temp / 'home', net=self.net)

    def run_line(self, line):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            ok = self.term.execute(line)
        return ok, out.getvalue()

    def good(self, line):
        ok, out = self.run_line(line)
        self.assertTrue(ok, f'{line!r} failed: {out}')
        return out

    def bad(self, line):
        ok, out = self.run_line(line)
        self.assertFalse(ok, f'{line!r} should have failed: {out}')
        return out
