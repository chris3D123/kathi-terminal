"""Run with:  python -m unittest discover tests"""
import contextlib
import io
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from support import KathiError, Terminal, TerminalCase

from kathi import banner, sprite, ui
from kathi.app import tokenize
from kathi.net import Net


class TerminalTest(TerminalCase):
    def test_every_original_command_still_works(self):
        for line in ('pd help', 'pd help advanced', 'cs home', 'ol version', 'ol versions',
                     'pd version info', 'ol open source', 'si file system', 'si filesystem',
                     'si system logs', 'si error logs', 'si list available info'):
            self.good(line)
        for line in ('cs close', 'cs exit'):
            self.term.running = True
            self.good(line)
            self.assertFalse(self.term.running)

    def test_unknown_command_suggests_one(self):
        self.assertIn('did you mean: pd help', self.bad('pd hlep'))

    def test_bundled_plugins_load(self):
        self.assertEqual({p.status for p in self.term.plugins.values()}, {'loaded'})

    def test_workspace_cannot_be_escaped(self):
        outside = self.temp / 'secret.txt'
        outside.write_text('secret')
        for line in ('fs cat ../../secret.txt', 'fs write ../../x hi', f'fs cat "{outside}"',
                     'fs cd ..', 'pd help > ../../out.txt', 'fs rm /', 'case new ../x'):
            out = self.bad(line)
            self.assertNotIn('secret\n', out)
        self.assertFalse((self.temp / 'x').exists())
        try:
            (self.term.files.root / 'link').symlink_to(outside)
        except OSError:
            return          # Windows without permission to make links
        self.bad('fs cat link')

    def test_files(self):
        self.good('fs write "my notes.txt" hello')
        self.bad('fs write')
        self.bad('fs write lonely')
        self.assertEqual(self.good('fs cat "my notes.txt"'), 'hello\n')
        self.assertIn('nothing found', self.good('tk iocs "my notes.txt"'))
        self.good('fs write a/b.txt one > two')
        self.assertEqual(self.good('fs cat a/b.txt'), 'one > two\n')
        self.bad('fs rm a')
        self.good('fs mv "my notes.txt" a')
        self.good('fs cd a')
        self.assertIn('my notes.txt', self.good('fs ls'))
        self.good('fs cd')
        self.good('fs rm a -r')

    def test_import_never_overwrites(self):
        source = self.temp / 'in.txt'
        source.write_text('data')
        self.good(f'fs import "{source}"')
        self.bad(f'fs import "{source}"')

    def test_lookups_record_findings_and_report(self):
        self.good('case new demo')
        self.good('case note it\'s "odd" > normal')
        out = self.good('nt dns https://Example.com/path')
        self.assertIn('93.184.216.34', out)
        self.assertIn('DMARC          missing', out)
        self.assertNotIn('\x1b', out)     # hostile escape codes are removed
        self.assertIn('Example Registrar', self.good('nt rdap example[.]com'))
        self.assertIn('TEST-NET', self.good('nt rdap 1.1.1.1'))
        certs = self.good('nt certs example.com')
        self.assertIn('2 names', certs)
        self.assertNotIn('evil.test', certs)
        self.good('case report')
        report = self.good('fs cat report.md')
        for text in ('it\'s "odd" > normal', 'nt dns https://Example.com/path',
                     'Example Registrar', 'sha256'):
            self.assertIn(text, report)

    def test_passive_mode_blocks_only_active_commands(self):
        self.good('cs passive on')
        self.assertIn('passive mode', self.bad('nt headers example.com'))
        self.bad('nt tls example.com')
        self.good('nt dns example.com A')
        self.good('cs passive off')
        self.assertIn('content-security-policy', self.good('nt headers example.com'))
        self.good('nt tls example.com')

    def test_bad_input_is_rejected(self):
        for line in ('nt dns not_a_domain', 'nt dns "a b.com"', 'nt tls example.com 99999',
                     'nt headers file:///etc/passwd', 'fs cat "open', 'tk decode b64 !!!',
                     'nt dns', 'si system logs many'):
            self.bad(line)

    def test_toolkit(self):
        self.assertEqual(self.good('tk encode b64 kathi crow'), 'a2F0aGkgY3Jvdw==\n')
        self.assertEqual(self.good('tk decode b64 a2F0aGkgY3Jvdw'), 'kathi crow\n')
        self.assertEqual(self.good('tk defang http://a.b.com'), 'hxxp[:]//a[.]b[.]com\n')
        self.assertEqual(self.good('tk refang hxxp[:]//a[.]b[.]com'), 'http://a.b.com\n')
        out = self.good('tk iocs go to hxxps://evil[.]example/x from 10.0.0.300 or 10.0.0.3')
        self.assertIn('https://evil.example/x', out)
        self.assertIn('10.0.0.3', out)
        self.assertNotIn('ipv4 (2)', out)
        self.good('fs write s.txt abc')
        self.assertIn('sha256', self.good('tk hash s.txt'))
        self.assertIn('unknown', self.good('tk meta s.txt'))

    def test_playbook(self):
        out = self.good('cs run domain example.com > recon.txt')
        self.assertIn('Example Registrar', out)
        self.assertIn('www.example.com', self.good('fs cat recon.txt'))
        self.assertIn('needs argument', self.bad('cs run domain'))
        self.good('fs write loop.kathi cs run loop.kathi')
        self.assertIn('nested too deep', self.run_line('cs run loop.kathi')[1])

    def test_plugin_lifecycle(self):
        self.good('pd plugin new demo')
        self.assertIn('crow', self.good('demo hello crow'))
        self.good('pd plugin disable demo')
        self.bad('demo hello')
        self.good('pd plugin enable demo')
        self.good('demo hello')

    def test_broken_plugin_does_not_break_kathi(self):
        (self.term.user_plugins / 'broken.py').write_text(
            "def register(k):\n"
            "    k.command('br one')(lambda t, a: None)\n"
            "    raise RuntimeError('boom')\n")
        (self.term.user_plugins / 'thief.py').write_text(
            "def register(k):\n    k.command('pd help')(lambda t, a: None)\n")
        (self.term.user_plugins / 'crashy.py').write_text(
            "def register(k):\n    k.command('crash now')(lambda t, a: 1 / 0)\n")
        self.good('pd reload')
        self.assertEqual(self.term.plugins['broken'].status, 'failed')
        self.assertEqual(self.term.plugins['thief'].status, 'failed')
        self.bad('br one')
        self.good('pd help')
        self.assertIn('ZeroDivisionError', self.bad('crash now'))
        self.assertIn('boom', self.good('si error logs 50'))

    def write_plugin(self, files):
        for name, text in files.items():
            path = self.term.user_plugins / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding='utf-8')

    def test_folder_plugin_with_nested_files(self):
        self.write_plugin({
            'multi/__init__.py':
                'from .deep.er import words\n'
                'def register(k):\n'
                "    k.command('multi say')(lambda t, a: print(words.text()))\n",
            'multi/deep/er/words.py':           # no __init__.py on the way down
                'from ...helper import shout\n'
                'def text():\n'
                "    return shout('one')\n",
            'multi/helper.py': 'def shout(s):\n    return s.upper()\n',
        })
        self.good('pd reload')
        self.assertIn('ONE', self.good('multi say'))
        # same size, same second: a cached .pyc would give the old answer
        self.write_plugin({'multi/helper.py': 'def shout(s):\n    return s.title()\n'})
        self.good('pd reload')
        self.assertIn('One', self.good('multi say'))
        self.assertEqual(list(self.term.user_plugins.rglob('*.pyc')), [])

    def test_new_folder_plugin(self):
        self.good('pd plugin new boxed folder')
        self.assertIn('crow', self.good('boxed hello crow'))
        self.good('pd plugin disable boxed')
        self.bad('boxed hello')
        self.good('pd plugin enable boxed')
        self.good('boxed hello')
        self.bad('pd plugin new other nonsense')

    def test_broken_folder_plugins(self):
        self.write_plugin({
            'half/__init__.py': 'from . import bad\ndef register(k):\n    pass\n',
            'half/bad.py': "raise RuntimeError('inner boom')\n",
            'noinit/code.py': 'x = 1\n',
            'bad-name/__init__.py': 'def register(k):\n    pass\n',
            'justdata/words.txt': 'hi',
        })
        self.good('pd reload')
        for name in ('half', 'noinit', 'bad-name'):
            self.assertEqual(self.term.plugins[name].status, 'failed', name)
        self.assertNotIn('justdata', self.term.plugins)
        self.assertFalse([m for m in sys.modules if m.startswith('kathi_plugin_half')])
        self.assertIn('inner boom', self.good('si error logs 80'))

    def test_single_file_wins_over_a_folder_of_the_same_name(self):
        self.write_plugin({
            'solo.py': "def register(k):\n    k.command('solo go')(lambda t, a: None)\n",
            'solo/helper.py': 'x = 1\n',
        })
        self.good('pd reload')
        self.assertEqual(self.term.plugins['solo'].status, 'loaded')
        self.good('solo go')

    def test_completion(self):
        self.assertIn('help ', self.term.complete('pd h', 'h'))
        self.assertIn('dns ', self.term.complete('nt ', ''))
        self.assertIn('playbooks/', self.term.complete('fs cat pl', 'pl'))
        self.good('fs write /playbooks/mine.kathi pd help')
        self.assertIn('/playbooks/mine.kathi ',
                      self.term.complete('fs cat /playbooks/m', '/playbooks/m'))

    def test_windows_paths_survive_parsing(self):
        self.assertEqual(tokenize(r'"C:\My Files\a.txt" C:\b'), [r'C:\My Files\a.txt', r'C:\b'])


class SpriteTest(unittest.TestCase):
    def test_mascots_render_32_by_16(self):
        for name, filename in banner.MASCOTS.items():
            pixels = sprite.load(banner.ASSETS / filename)
            self.assertEqual((len(pixels), len(pixels[0])), (32, 32), name)
            for truecolor in (True, False):
                lines = sprite.render(pixels, truecolor)
                self.assertEqual(len(lines), 16)
                self.assertEqual({len(ui.strip_ansi(s)) for s in lines}, {32})

    def test_background_is_see_through_but_the_crow_is_not(self):
        for filename in banner.MASCOTS.values():
            pixels = sprite.load(banner.ASSETS / filename)
            self.assertEqual(pixels[0][0], sprite.CLEAR)
            self.assertEqual(pixels[16][16][3], 255)

    def test_mascot_draws_inside_a_running_command(self):
        ui.COLOR, before = True, ui.COLOR
        self.addCleanup(setattr, ui, 'COLOR', before)
        with tempfile.TemporaryDirectory() as folder:
            out = io.TextIOWrapper(io.BytesIO(), encoding='utf-8')
            with contextlib.redirect_stdout(out):
                self.assertTrue(Terminal(folder).execute('cs mascot'))
            out.flush()
            self.assertIn('▀', out.buffer.getvalue().decode())

    def test_christmas_mascot_in_december(self):
        self.assertEqual(banner.seasonal_mascot(date(2026, 12, 25)), 'christmas')
        self.assertEqual(banner.seasonal_mascot(date(2027, 1, 2)), 'classic')


class Handler(BaseHTTPRequestHandler):
    def do_HEAD(self):
        if self.path == '/nohead':
            self.send_response(405)
        elif self.path == '/moved':
            self.send_response(301)
            self.send_header('Location', 'http://elsewhere.invalid/')
        else:
            self.send_response(200)
        self.end_headers()

    def do_GET(self):
        if self.path == '/missing':
            self.send_error(404)
            return
        if self.path in ('/denied', '/busy'):
            self.send_error(401 if self.path == '/denied' else 429)
            return
        if self.path == '/forward':
            self.send_response(302)
            self.send_header('Location', '/json')
            self.end_headers()
            return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"ok": true}' if self.path == '/json' else b'not json')

    def log_message(self, *args):
        pass


class NetTest(unittest.TestCase):
    """The real network code against a server on this machine."""

    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f'http://127.0.0.1:{cls.server.server_port}'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_json(self):
        self.assertEqual(Net().get_json(self.base + '/json'), {'ok': True})
        for bad in ('/missing', '/text'):
            with self.assertRaises(KathiError):
                Net().get_json(self.base + bad)
        with self.assertRaises(KathiError):
            Net().get_json('file:///etc/passwd')

    def test_api_keys_are_never_forwarded(self):
        self.assertEqual(Net().get_json(self.base + '/forward'), {'ok': True})
        secret = {'x-apikey': 'a' * 64}
        with self.assertRaisesRegex(KathiError, 'answered 302'):
            Net().get_json(self.base + '/forward', headers=secret)
        with self.assertRaisesRegex(KathiError, 'rejected your API key'):
            Net().get_json(self.base + '/denied', headers=secret)
        with self.assertRaisesRegex(KathiError, 'rate limit'):
            Net().get_json(self.base + '/busy')
        with self.assertRaises(KathiError) as caught:
            Net().get_json(self.base + '/json', headers={'x-apikey': 'secret\nvalue'})
        self.assertNotIn('secret', str(caught.exception))

    def test_head_does_not_follow_redirects(self):
        status, headers = Net().head(self.base + '/moved')
        self.assertEqual((status, headers['Location']), (301, 'http://elsewhere.invalid/'))
        self.assertEqual(Net().head(self.base + '/nohead')[0], 200)

    @unittest.skipUnless(shutil.which('openssl'), 'needs openssl')
    def test_untrusted_certificate_is_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            key, cert = Path(folder, 'key.pem'), Path(folder, 'cert.pem')
            subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes',
                            '-keyout', key, '-out', cert, '-days', '1', '-subj', '/CN=localhost'],
                           check=True, capture_output=True)
            server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
            server.handle_error = lambda *args: None
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(cert, key)
            server.socket = context.wrap_socket(server.socket, server_side=True)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                with self.assertRaisesRegex(KathiError, 'NOT valid'):
                    Net().certificate('127.0.0.1', server.server_port)
            finally:
                server.shutdown()
                server.server_close()


if __name__ == '__main__':
    unittest.main()
