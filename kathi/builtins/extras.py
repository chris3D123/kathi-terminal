"""Playbooks, API keys, aliases, themes, snow and the health check."""
import getpass
import platform
import re
import sys
import time
from pathlib import Path

from .. import banner, sprite, ui
from ..errors import KathiError, UsageError

try:
    import readline
except ImportError:
    readline = None

BUNDLED_PLAYBOOKS = Path(__file__).resolve().parent.parent.parent / 'playbooks'
SIMPLE_NAME = re.compile(r'^[A-Za-z0-9_-]{1,30}$')


def find_playbook(term, name):
    """A path in the workspace, then your /playbooks, then the bundled ones."""
    path = term.files.resolve(name)
    if path.is_file():
        return path
    if SIMPLE_NAME.match(name):
        for path in (term.files.resolve(f'/playbooks/{name}.kathi'),
                     BUNDLED_PLAYBOOKS / f'{name}.kathi'):
            if path.is_file():
                return path
    raise KathiError(f'no playbook called {name}, see: cs playbooks')


def description(path):
    first = path.read_text(encoding='utf-8', errors='replace').split('\n', 1)[0]
    return first.lstrip('# ').strip() if first.startswith('#') else ''


def register(kathi):
    command = kathi.command

    # ---- playbooks --------------------------------------------------------

    @command('cs run', usage='cs run <playbook> [arguments]', min_args=1, files=True,
             summary='run a file of commands')
    def run(term, args):
        term.run_script(find_playbook(term, args[0]), args[1:])

    @command('cs playbooks', summary='list ready-made routines')
    def playbooks(term, args):
        found = {p.stem: p for p in BUNDLED_PLAYBOOKS.glob('*.kathi')}
        found.update({p.stem: p for p in term.files.resolve('/playbooks').glob('*.kathi')
                      if p.is_file()})
        ui.table(('playbook', 'what it does'),
                 [(name, description(path)) for name, path in sorted(found.items())])

    # ---- API keys ---------------------------------------------------------

    @command('cs key', usage='cs key <set|remove> <service>  or  cs key list', min_args=1,
             secret=True, redirect=False, summary='save API keys safely')
    def key(term, args):
        action = args[0]
        if action == 'list' and len(args) == 1:
            for name in term.keys.names():
                ui.item(f'{name}: saved')
            if not term.keys.names():
                ui.info('no keys saved')
            return
        if len(args) != 2 or action not in ('set', 'remove'):
            if len(args) > 2:
                raise KathiError('never type a key on the command line, '
                                 'run "cs key set <service>" and paste it when asked')
            raise UsageError()
        service = args[1].lower()
        if action == 'remove':
            term.keys.remove(service)
            ui.ok(f'removed the {service} key')
            return
        try:
            value = getpass.getpass('paste the key (it stays hidden): ')
        except EOFError:
            raise KathiError('no key entered') from None
        term.keys.set(service, value)
        ui.ok(f'saved the {service} key')

    # ---- aliases and looks ------------------------------------------------

    @command('cs alias', usage='cs alias [name command...]', raw=True, redirect=False,
             summary='make your own shortcuts')
    def alias(term, args):
        aliases = dict(term.config['aliases'])
        if not args:
            for name, target in sorted(aliases.items()):
                ui.field(name, target)
            if not aliases:
                ui.info('none yet, example: cs alias dns nt dns')
            return
        parts = args[0].split(None, 1)
        if len(parts) < 2:
            raise UsageError()
        name, target = parts[0].lower(), parts[1]
        taken = {key.split()[0] for key in term.registry.keys()}
        if not SIMPLE_NAME.match(name) or name in taken:
            raise KathiError(f'"{name}" cannot be used as an alias')
        if not term.registry.find(target.split())[0]:
            raise KathiError(f'"{target}" is not a command')
        aliases[name] = target
        term.config['aliases'] = aliases
        ui.ok(f'{name} now means {target}')

    @command('cs unalias', usage='cs unalias <name>', min_args=1, summary='remove a shortcut')
    def unalias(term, args):
        aliases = dict(term.config['aliases'])
        if aliases.pop(args[0].lower(), None) is None:
            raise KathiError(f'no alias called {args[0]}')
        term.config['aliases'] = aliases
        ui.ok('removed')

    @command('cs theme', usage=f'cs theme [{"|".join(ui.THEMES)}]', summary='change colors')
    def theme(term, args):
        if not args:
            ui.field('theme', term.config['theme'])
            return
        if args[0] not in ui.THEMES:
            raise UsageError()
        term.config['theme'] = args[0]
        ui.use_theme(args[0])
        ui.heading(f'theme set to {args[0]}')

    @command('cs snow', redirect=False, summary='let it snow (Ctrl+C stops)')
    def snow(term, args):
        if not (sys.stdout.isatty() and banner.mascot_lines('christmas')):
            raise KathiError('snow needs a color terminal with UTF-8')
        pixels = sprite.load(banner.ASSETS / banner.MASCOTS['christmas'])
        drawn = 0
        print('\x1b[?25l', end='')                 # hide the cursor
        try:
            for picture in sprite.snowfall(pixels, 60):
                if drawn:
                    print(f'\x1b[{drawn}F', end='')       # back to the top
                lines = sprite.render(picture)
                print('\n'.join(lines), flush=True)
                drawn = len(lines)
                time.sleep(0.1)
        except KeyboardInterrupt:
            print()
        finally:
            print('\x1b[?25h', end='', flush=True)

    # ---- health check -----------------------------------------------------

    @command('si doctor', summary='check your setup and the online services')
    def doctor(term, args):
        ui.heading('this computer')
        ui.field('python', platform.python_version())
        ui.field('system', platform.system())
        ui.field('colors', 'yes' if ui.COLOR else 'no')
        ui.field('true color', 'yes' if sprite.supports_truecolor() else 'no, using 256')
        ui.field('tab complete', 'yes' if readline else 'not available on this system')
        ui.field('data folder', term.home)
        failed = [p.name for p in term.plugins.values() if p.status == 'failed']
        ui.field('plugins', f'failed: {", ".join(failed)}' if failed else 'all fine')
        ui.field('saved keys', ', '.join(term.keys.names()) or 'none')
        print()
        ui.heading('online services (one harmless test lookup each)')
        for name, (_, check) in sorted(term.registry.checks.items()):
            try:
                note = check(term)
                ui.item(f'{name:<20}{note or "ok"}')
            except KathiError as err:
                ui.warn(f'  {name}: FAILED - {err}')
            except Exception as err:
                ui.warn(f'  {name}: FAILED - unexpected answer ({type(err).__name__})')
                term.logs.error(f'doctor {name}: {err!r}')
