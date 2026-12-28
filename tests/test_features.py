"""Tests for the 2.1 features."""
import json
import os
import random
import re
import tempfile
import unittest
import zipfile
from unittest import mock

from support import ROOT, FakeNet, KathiError, Terminal, TerminalCase

from kathi import banner, report, sprite, ui
from kathi.storage import sha256_of
from kathi.targets import clean_host

KEY = 'a1b2c3d4' * 8

PHISH = b"""Return-Path: <bounce@mailer.attacker.example>
Received: from inside.mail.example (10.0.0.5) by mx.victim.example
Received: from evil-host.example ([203.0.113.7]) by inside.mail.example
Authentication-Results: mx.victim.example; spf=fail smtp.mailfrom=attacker.example; dkim=none
From: "security@yourbank.example" <alerts@yourbank-login.example>
Reply-To: help@attacker.example
Subject: =?utf-8?q?Your_account_is_locked?=
Content-Type: multipart/mixed; boundary=b

--b
Content-Type: text/html; charset=utf-8

<p>Click <a href="http://198.51.100.9/login">www.yourbank.example</a></p>
--b
Content-Type: application/octet-stream
Content-Disposition: attachment; filename="invoice.pdf.exe"
Content-Transfer-Encoding: base64

TVqQAAMAAAA=
--b--
"""


class IntelTest(TerminalCase):
    def test_ports(self):
        out = self.good('nt ports 1.1.1.1')
        self.assertIn('53, 443', out)
        self.assertIn('CVE-2000-0001', out)
        self.assertIn('93.184.216.34', self.good('nt ports example.com'))
        self.assertIn('nothing known', self.good('nt ports 9.9.9.9'))

    def test_private_addresses_are_never_sent_out(self):
        self.term.keys.set('virustotal', KEY)
        for line in ('nt ports 192.168.1.1', 'nt vt 10.0.0.1', 'nt rdap 127.0.0.1'):
            self.assertIn('private', self.bad(line))
        self.assertEqual(self.net.asked, [])

    def test_wayback(self):
        out = self.good('nt wayback https://example.com/')
        self.assertIn('1997-01-01', out)
        self.assertIn('https://web.archive.org/web/20200101000000/https://example.com/', out)
        self.assertIn('url=example.com&', self.net.asked[-1][0])

    def test_virustotal_needs_a_key(self):
        self.assertIn('cs key set virustotal', self.bad('nt vt example.com'))
        self.assertEqual(self.net.asked, [])

    def test_virustotal(self):
        self.term.keys.set('virustotal', KEY)
        self.good('fs write sample.bin not really malware')
        out = self.good('nt vt sample.bin')
        url, headers = self.net.asked[-1]
        self.assertTrue(url.endswith('files/' + sha256_of(self.term.files.file('sample.bin'))))
        self.assertEqual(headers, {'x-apikey': KEY})
        self.assertIn('3 malicious, 1 suspicious, of 64 engines', out)
        self.assertNotIn(KEY, out)
        self.assertIn('never seen', self.good('nt vt ' + '0' * 64))
        self.good('nt vt example.com')
        self.assertIn('/domains/example.com', self.net.asked[-1][0])


class KeyTest(TerminalCase):
    def test_set_hidden_list_and_remove(self):
        with mock.patch('getpass.getpass', return_value=KEY):
            out = self.good('cs key set virustotal')
        self.assertNotIn(KEY, out)
        self.assertEqual(self.term.keys.get('virustotal'), KEY)
        if os.name != 'nt':
            self.assertEqual(self.term.keys.path.stat().st_mode & 0o777, 0o600)
        self.assertIn('virustotal: saved', self.good('cs key list'))
        self.good('cs key remove virustotal')
        self.assertIsNone(self.term.keys.get('virustotal'))

    def test_a_key_typed_on_the_command_line_is_never_logged(self):
        self.assertIn('never type a key', self.bad(f'cs key set virustotal {KEY}'))
        self.good('cs alias k cs key')
        self.bad(f'k set virustotal {KEY}')
        for name in ('system', 'error'):
            self.assertNotIn(KEY, '\n'.join(self.term.logs.tail(name, 100)))

    def test_nonsense_is_not_saved(self):
        with mock.patch('getpass.getpass', return_value='two words\nand a newline'):
            self.bad('cs key set virustotal')
        self.assertEqual(self.term.keys.names(), [])

    def test_environment_variable(self):
        with mock.patch.dict(os.environ, {'KATHI_KEY_VIRUSTOTAL': KEY}):
            self.assertEqual(self.term.keys.get('virustotal'), KEY)


class PhishingTest(TerminalCase):
    def setUp(self):
        super().setUp()
        (self.term.files.root / 'mail.eml').write_bytes(PHISH)

    def test_email_warnings(self):
        out = self.good('tk email mail.eml')
        for expected in ('Your account is locked', 'Reply-To goes to a different domain',
                         'Return-Path goes to', 'shows a different address', 'SPF check: fail',
                         'a link reads www[.]yourbank[.]example', 'invoice.pdf.exe',
                         'risky attachment type', 'hop 1          evil-host[.]example'):
            self.assertIn(expected, out)
        self.assertNotIn('http://198', out)      # nothing clickable

    def test_phishing_playbook_and_case(self):
        self.good('case new phish')
        self.good(f'fs import "{self.term.files.root / "mail.eml"}" mail.eml')
        self.good('cs run phishing mail.eml')
        findings = self.good('fs cat findings.md')
        self.assertIn('tk email mail.eml', findings)
        self.assertIn('tk iocs mail.eml', findings)

    def test_playbook_argument_with_a_space(self):
        (self.term.files.root / 'my mail.eml').write_bytes(PHISH)
        self.assertIn('Your account is locked', self.good('cs run phishing "my mail.eml"'))

    def test_ordinary_link_text_is_not_a_warning(self):
        (self.term.files.root / 'ok.eml').write_bytes(
            b'From: a@shop.example\nContent-Type: text/html\n\n'
            b'<a href="https://shop.example/a">version 2.0</a>'
            b'<a href="https://shop.example/b">invoice.pdf</a>'
            b'<a href="https://cdn.shop.example/c">shop.example</a>')
        self.assertIn('No obvious warning', self.good('tk email ok.eml'))

    def test_broken_email_does_not_crash(self):
        (self.term.files.root / 'junk.eml').write_bytes(os.urandom(5000))
        self.good('tk email junk.eml')
        self.good('fs write odd.eml From: =?nope?q?x?=')
        self.good('tk email odd.eml')

    def test_url_tricks(self):
        out = self.good('tk url http://paypal.com@203.0.113.5:8080/a.exe?next=https://x.example')
        for expected in ('not encrypted', 'has an "@"', 'bare IP', 'unusual port 8080',
                         'risky file', 'second link'):
            self.assertIn(expected, out)
        self.assertIn('xn--', self.good('tk url https://pаypal.com'))     # Cyrillic a
        self.assertIn('shortener', self.good('tk url hxxps://bit[.]ly/abc'))
        self.assertIn('No obvious warning', self.good('tk url example.com'))
        self.assertIn('not a web link', self.good('tk url javascript:alert(1)'))
        self.bad('tk url http://[oops')


class CaseToolsTest(TerminalCase):
    def setUp(self):
        super().setUp()
        self.good('case new demo')
        self.good('case note <script>alert(1)</script> seen on the page')
        self.good('fs write evidence.txt original')

    def test_report_is_safe_html(self):
        self.good('case report')
        page = self.good('fs cat report.html')
        self.assertIn('&lt;script&gt;', page)
        self.assertNotIn('<script>', page)
        self.assertNotIn('<script>', report.to_html('~~~~\n</pre><script>\n~~~~', '<script>'))

    def test_verify_spots_changes(self):
        self.bad('case verify')
        self.good('case report')
        self.assertIn('all files match', self.good('case verify'))
        self.good('fs append evidence.txt tampered')
        self.good('fs write extra.txt new')
        out = self.good('case verify')
        self.assertIn('changed: evidence.txt', out)
        self.assertIn('new: extra.txt', out)
        self.good('fs rm evidence.txt')
        self.assertIn('missing: evidence.txt', self.good('case verify'))

    def test_export_never_reseals(self):
        self.good('case report')
        self.good('fs append evidence.txt tampered')
        self.assertIn('changed since the last report', self.good('case export'))
        self.assertIn('changed: evidence.txt', self.good('case verify'))
        self.assertIn('changed since the previous report: evidence.txt', self.good('case report'))

    def test_export_and_find(self):
        self.good('case export')
        self.good('case export')
        archives = list((self.term.files.root / 'exports').glob('*.zip'))
        self.assertEqual(len(archives), 2)
        with zipfile.ZipFile(archives[0]) as archive:
            self.assertLessEqual({'demo/notes.md', 'demo/report.html', 'demo/manifest.json',
                                  'demo/evidence.txt'}, set(archive.namelist()))
        self.assertIn('/cases/demo/evidence.txt:1  original', self.good('case find ORIGINAL'))
        self.assertIn('no matches', self.good('case find zebra'))


class ConsoleTest(TerminalCase):
    def test_aliases(self):
        self.good('cs alias dns nt dns')
        self.assertIn('93.184.216.34', self.good('dns example.com A'))
        self.assertIn('dns ', self.term.complete('d', 'd'))
        for line in ('cs alias nt pd help', 'cs alias x nothing here', 'cs alias only'):
            self.bad(line)
        self.good('cs unalias dns')
        self.bad('dns example.com')

    def test_damaged_settings_do_not_stop_kathi(self):
        (self.term.home / 'config.json').write_text('{"aliases": 5, "theme": null}')
        self.term.files.resolve('/playbooks').rmdir()
        self.good('fs write /playbooks now a file')
        self.term = type(self.term)(self.term.home, net=self.net)
        self.good('pd help')
        self.bad('nonsense')

    def test_theme_is_remembered(self):
        self.addCleanup(ui.use_theme, 'crow')
        self.good('cs theme matrix')
        self.assertEqual(ui.accent(), 'green')
        saved = json.loads((self.term.home / 'config.json').read_text())
        self.assertEqual(saved['theme'], 'matrix')
        self.bad('cs theme nope')

    def test_playbooks_are_listed(self):
        self.good('fs write /playbooks/mine.kathi # my own routine')
        out = self.good('cs playbooks')
        for name in ('domain', 'ip', 'phishing', 'mine', 'my own routine'):
            self.assertIn(name, out)

    def test_every_bundled_playbook_runs(self):
        (self.term.files.root / 'mail.eml').write_bytes(PHISH)
        for line in ('cs run domain example.com', 'cs run ip 1.1.1.1',
                     'cs run phishing mail.eml'):
            self.assertNotIn('failed', self.good(line).split('route')[0])

    def test_doctor(self):
        out = self.good('si doctor')
        for service in ('dns.google', 'rdap.org', 'crt.sh', 'shodan internetdb',
                        'wayback machine'):
            self.assertRegex(out, service + r' +ok')
        self.assertIn('skipped, no key', out)
        self.assertNotIn('FAILED', out)

        def down(url, headers=None):
            raise KathiError('could not reach it')

        self.net.get_json = down
        self.assertIn('dns.google: FAILED - could not reach it', self.good('si doctor'))
        self.net.get_json = lambda url, headers=None: None
        self.assertIn('unexpected answer', self.good('si doctor'))

    def test_snow_needs_a_real_terminal(self):
        self.bad('cs snow')

    def test_snowfall_keeps_the_crow(self):
        pixels = sprite.load(banner.ASSETS / banner.MASCOTS['christmas'])
        pictures = list(sprite.snowfall(pixels, 5, rng=random.Random(1)))
        self.assertEqual(len(pictures), 5)
        self.assertEqual((len(pictures[0]), len(pictures[0][0])), (32, 48))
        self.assertNotEqual(pictures[0], pictures[1])
        self.assertIn((235, 235, 245, 255), [p for row in pictures[0] for p in row])


class ProjectTest(unittest.TestCase):
    def test_every_file_is_explained(self):
        explained = (ROOT / 'FILES.md').read_text(encoding='utf-8')
        for path in ROOT.rglob('*'):
            relative = path.relative_to(ROOT)
            if path.is_file() and not {'__pycache__', '.git', 'build', 'dist'} & set(relative.parts):
                self.assertIn(f'`{relative.as_posix()}`', explained)

    def test_every_command_is_in_commands_txt(self):
        text = (ROOT / 'COMMANDS.txt').read_text(encoding='utf-8')
        terminal = Terminal(tempfile.mkdtemp(), net=FakeNet())
        for command in terminal.registry.commands.values():
            self.assertRegex(text, rf'(?m)^{re.escape(command.name)}(\s|$)')

    def test_domains_are_cleaned(self):
        self.assertEqual(clean_host('hxxps://Bücher[.]example/x'), 'xn--bcher-kva.example')


if __name__ == '__main__':
    unittest.main()
