"""The terminal itself: reads a line, finds the command, runs it."""
import argparse
import contextlib
import difflib
import io
import os
import re
import shlex
import sys
import traceback
from pathlib import Path

from . import VERSION, banner, builtins, plugins, ui
from .errors import KathiError, UsageError
from .net import Net
from .registry import Registry
from .storage import Cases, Config, Keys, Logs, Workspace

try:
    import readline
except ImportError:          # Windows has no readline
    readline = None

def tokenize(text):
    lexer = shlex.shlex(text, posix=True)
    lexer.whitespace_split = True
    lexer.commenters = ''
    lexer.escape = ''          # keep Windows paths like C:\Users intact
    try:
        return list(lexer)
    except ValueError:
        raise KathiError('unfinished quote') from None


class _Tee(io.TextIOBase):
    """Prints as normal and keeps a copy."""

    def __init__(self, stream):
        self.stream = stream
        self.copy = io.StringIO()

    def write(self, text):
        self.copy.write(text)
        return self.stream.write(text)

    def flush(self):
        self.stream.flush()

    def isatty(self):
        return self.stream.isatty()

    @property
    def encoding(self):
        return self.stream.encoding


class Terminal:
    def __init__(self, home, net=None):
        self.home = Path(home).expanduser()
        self.home.mkdir(parents=True, exist_ok=True)
        self.user_plugins = self.home / 'plugins'
        self.user_plugins.mkdir(exist_ok=True)

        self.config = Config(self.home / 'config.json')
        self.logs = Logs(self.home / 'logs')
        self.keys = Keys(self.home / 'keys.json')
        ui.use_theme(self.config['theme'])
        self.files = Workspace(self.home / 'workspace')
        self.cases = Cases(self.files)
        with contextlib.suppress(KathiError, OSError):
            self.files.resolve('/playbooks').mkdir(exist_ok=True)   # your own go here
        self.net = net or Net()

        self.running = True
        self.depth = 0
        self.load_commands()

    def load_commands(self):
        self.registry = Registry()
        builtins.register_all(self.registry)
        self.plugins = plugins.load_all(
            self.registry, [plugins.BUNDLED, self.user_plugins],
            self.config['disabled_plugins'], self.logs)

    # ---- running commands -------------------------------------------------

    def expand(self, line):
        """Applies your aliases. A real command always wins over an alias."""
        words = line.split(None, 1)
        if not words or self.registry.find(line.split())[0]:
            return line
        target = self.config['aliases'].get(words[0].lower())
        return ' '.join([target, *words[1:]]) if target else line

    def execute(self, line):
        """Runs one line. Returns False if it failed."""
        line = line.strip()
        if not line or line.startswith('#'):
            return True
        line = self.expand(line)
        command, size = self.registry.find(line.split())
        if not command:
            self._not_found(line)
            return False
        parts = line.split(None, size)
        rest = parts[size] if len(parts) > size else ''
        shown = command.name if command.secret else line   # never log secrets
        self.logs.system(f'command: {shown}')
        try:
            self._run(command, line, rest)
            return True
        except UsageError as err:
            if str(err):
                ui.error(str(err))
            ui.info(f'usage: {command.usage}')
        except KathiError as err:
            ui.error(str(err))
            self.logs.error(f'{shown}: {err}')
        except KeyboardInterrupt:
            print()
            ui.warn('cancelled')
        except Exception as err:          # a bug must never close the terminal
            ui.error(f'{type(err).__name__} while running that (details: si error logs)')
            self.logs.error(f'{shown}\n{traceback.format_exc()}')
        return False

    def _run(self, command, line, rest):
        target = None
        if command.redirect:
            match = re.search(r'(?:^|\s)>\s+("[^"]+"|\S+)\s*$', rest)
            if match:
                target = match.group(1).strip('"')
                rest = rest[:match.start()].strip()

        args = ([rest] if rest else []) if command.raw else tokenize(rest)
        if len(args) < command.min_args:
            raise UsageError()
        if command.contact == 'active' and self.config['passive']:
            raise KathiError('passive mode is on: this would contact the target (cs passive off)')

        if target:
            self.files.resolve(target)    # fail before doing any work
        tee = _Tee(sys.stdout)
        with contextlib.redirect_stdout(tee):
            command.handler(self, args)
        output = ui.strip_ansi(tee.copy.getvalue())

        if target:
            saved = self.files.write(target, output)
            ui.ok(f'saved to {self.files.virtual(saved)}')
        if command.record and self.cases.current:
            self.cases.record(line, output)

    def _not_found(self, line):
        words = line.split()
        guess = difflib.get_close_matches(' '.join(words[:2]).lower(), self.registry.keys(), 1, 0.6)
        ui.error('command not found')
        if guess:
            ui.info(f'did you mean: {guess[0]}')

    def run_script(self, path, arguments):
        """Runs a playbook. {1}, {2}... are replaced by the arguments."""
        if self.depth >= 3:
            raise KathiError('playbooks are nested too deep')
        lines = path.read_text(encoding='utf-8').splitlines()
        lines = [s.strip() for s in lines if s.strip() and not s.lstrip().startswith('#')]

        def fill(match):
            index = int(match.group(1)) - 1
            if not 0 <= index < len(arguments):
                raise KathiError(f'this playbook needs argument {match.group(0)}')
            value = arguments[index]
            return f'"{value}"' if re.search(r'\s', value) else value

        lines = [re.sub(r'\{(\d)\}', fill, s) for s in lines]
        self.depth += 1
        try:
            failed = 0
            for line in lines:
                if not self.running:
                    break
                print(ui.paint(f'> {line}', 'dim'))
                failed += not self.execute(line)
                print()
        finally:
            self.depth -= 1
        if failed:
            ui.warn(f'{failed} step(s) failed')

    # ---- the interactive loop ---------------------------------------------

    def prompt(self):
        tag = f'[{self.cases.current}]' if self.cases.current else ''
        if self.config['passive']:
            tag += '(passive)'
        text = f'$KathiInput{tag}$> '
        if not ui.COLOR:
            return text
        start, end = f'\x1b[1;{ui.code(ui.accent())}m', '\x1b[0m'
        if readline:                      # tell readline these take no space
            start, end = f'\x01{start}\x02', f'\x01{end}\x02'
        return f'{start}{text}{end}'

    def complete(self, buffer, text):
        """Possible endings for the word being typed."""
        before = buffer[:len(buffer) - len(text)].lower().split()
        options = set()
        if not before:
            options.update(name + ' ' for name in self.config['aliases'])
        for key in self.registry.keys():
            words = key.split()
            if len(words) > len(before) and words[:len(before)] == before:
                options.add(words[len(before)] + ' ')
        command, _ = self.registry.find(before)
        if command and command.files:
            folder, _, _ = text.rpartition('/')
            prefix = text[:len(text) - len(text.rpartition('/')[2])]
            try:
                base = self.files.resolve(folder or ('/' if prefix else '.'))
                options |= {prefix + p.name + ('/' if p.is_dir() else ' ') for p in base.iterdir()}
            except (KathiError, OSError):
                pass
        return sorted(o for o in options if o.startswith(text))

    def _setup_readline(self):
        if not readline:
            return None
        libedit = 'libedit' in (readline.__doc__ or '')
        # the two line editors write history differently, so keep separate files
        history = self.home / ('history_libedit' if libedit else 'history')
        matches = []

        def completer(text, state):
            if state == 0:
                matches[:] = self.complete(readline.get_line_buffer()[:readline.get_endidx()], text)
            return matches[state] if state < len(matches) else None

        readline.set_completer(completer)
        readline.set_completer_delims(' \t')
        readline.parse_and_bind('bind ^I rl_complete' if libedit else 'tab: complete')
        with contextlib.suppress(OSError):
            readline.read_history_file(history)
        readline.set_history_length(1000)
        return history

    def _forget_secret(self, line):
        """Takes a line with a pasted key back out of the arrow-up history."""
        words = self.expand(line.strip()).split()
        command, size = self.registry.find(words)
        if readline and command and command.secret and any(len(w) >= 16 for w in words[size:]):
            with contextlib.suppress(ValueError):
                readline.remove_history_item(readline.get_current_history_length() - 1)

    def run(self, show_banner=True):
        history = self._setup_readline()
        if show_banner:
            ui.clear()
            banner.welcome()
        failed = [p.name for p in self.plugins.values() if p.status == 'failed']
        if failed:
            ui.warn(f'plugins that failed to load: {", ".join(failed)} (see si error logs)')
        self.logs.system('terminal started')
        while self.running:
            try:
                line = input(self.prompt())
            except EOFError:
                print()
                break
            except KeyboardInterrupt:
                print()
                ui.info('type "cs close" to exit')
                continue
            self.execute(line)
            self._forget_secret(line)
        if history:
            with contextlib.suppress(OSError):
                readline.write_history_file(history)
        self.logs.system('terminal closed')


def main(argv=None):
    parser = argparse.ArgumentParser(prog='kathi', description='KATHI OSINT terminal')
    parser.add_argument('-c', '--command', action='append', default=[],
                        help='run a command and exit (can be repeated)')
    parser.add_argument('--home', default=os.environ.get('KATHI_HOME', '~/.kathi'),
                        help='data folder (default: ~/.kathi)')
    parser.add_argument('--no-banner', action='store_true')
    parser.add_argument('--version', action='version', version=f'KATHI {VERSION}')
    options = parser.parse_args(argv)

    ui.setup()
    terminal = Terminal(options.home)
    if options.command:
        results = [terminal.execute(line) for line in options.command if terminal.running]
        return 0 if all(results) else 1
    terminal.run(show_banner=not options.no_banner)
    return 0
