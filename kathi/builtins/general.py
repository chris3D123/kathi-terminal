"""pd (help and plugins), cs (console), ol (links) and si (system info)."""
import importlib.util

from .. import (CREATOR_URL, PATCH_NOTES, RELEASES_URL, REPO_URL, UPDATE_NAME,
                VERSION, banner, plugins, ui)
from ..errors import KathiError, UsageError

# Windows has no readline, so don't promise Tab there
TAB_HINT = 'Tab completes.  ' if importlib.util.find_spec('readline') else ''

GROUPS = {
    'pd': 'help, version and plugins',
    'cs': 'console control',
    'ol': 'online links',
    'si': 'system information',
    'fs': 'your files',
    'case': 'investigations',
    'nt': 'network lookups',
    'tk': 'offline toolkit',
}


def _show_commands(commands):
    width = max(len(c.usage) for c in commands)
    for c in sorted(commands, key=lambda c: c.name):
        tag = '' if c.contact == 'offline' else ui.paint(f'  [{c.contact}]', 'yellow')
        print(f'  {c.usage:<{width}}  {ui.paint(c.summary, "dim")}{tag}')


def register(kathi):
    command = kathi.command

    # ---- pd ---------------------------------------------------------------

    @command('pd help', usage='pd help [group or command]', summary='show help')
    def help_(term, args):
        everything = term.registry.commands.values()
        if args:
            wanted = ' '.join(args).lower()
            matches = [c for c in everything
                       if wanted in (c.name, c.group) or c.name.startswith(wanted + ' ')]
            if not matches:
                raise KathiError(f'no help for "{wanted}"')
            _show_commands(matches)
            return
        ui.heading('command groups')
        for group in dict.fromkeys([*GROUPS, *sorted(c.group for c in everything)]):
            if any(c.group == group for c in everything):
                ui.field(f'pd help {group}', GROUPS.get(group, 'from a plugin'))
        print()
        ui.info(f'pd help advanced  lists every command.  {TAB_HINT}"> file" saves output.')

    @command('pd help advanced', summary='list every command')
    def help_advanced(term, args):
        _show_commands(list(term.registry.commands.values()))
        print()
        ui.info('[passive] asks a third-party service   [active] connects to the target')

    @command('pd version info', aliases=('pd version',), summary='version and patch notes')
    def version_info(term, args):
        ui.field('version', f'V{VERSION}')
        ui.field('update', UPDATE_NAME)
        ui.field('patch notes', '')
        for note in PATCH_NOTES:
            ui.item(f'- {note}')

    @command('pd plugins', summary='list plugins')
    def list_plugins(term, args):
        if not term.plugins:
            ui.info('no plugins found')
            return
        ui.table(('plugin', 'status', 'commands', 'description'),
                 [(p.name, p.status, p.commands, p.description) for p in term.plugins.values()])
        ui.info(f'your own plugins go in: {term.user_plugins}')

    @command('pd plugin new', usage='pd plugin new <name> [folder]', min_args=1,
             summary='create a plugin from a template')
    def new_plugin(term, args):
        name = args[0].lower()
        kind = [a.lower() for a in args[1:]]
        if kind not in ([], ['folder']):
            raise UsageError()
        if not plugins.PLUGIN_NAME.match(name):
            raise KathiError('plugin names: lowercase letters, numbers and _')
        taken = {c.group for c in term.registry.commands.values()} | set(term.config['aliases'])
        if name in term.plugins or name in taken:
            raise KathiError(f'"{name}" is already taken')
        file = term.user_plugins / f'{name}.py'
        folder = term.user_plugins / name
        for existing in (file, folder):
            if existing.exists():
                raise KathiError(f'{existing} already exists')
        if kind:
            folder.mkdir()
            for filename, text in plugins.FOLDER_TEMPLATE.items():
                (folder / filename).write_text(text.replace('{name}', name), encoding='utf-8')
        else:
            file.write_text(plugins.TEMPLATE.replace('{name}', name), encoding='utf-8')
        path = folder if kind else file
        term.load_commands()
        ui.ok(f'created {path}')
        ui.info(f'try "{name} hello", edit the file, then "pd reload"')

    def toggle(term, name, enabled):
        if name not in term.plugins:
            raise KathiError(f'no plugin called "{name}"')
        disabled = set(term.config['disabled_plugins'])
        disabled.discard(name) if enabled else disabled.add(name)
        term.config['disabled_plugins'] = sorted(disabled)
        term.load_commands()
        ui.ok(f'{name} {"enabled" if enabled else "disabled"}')

    @command('pd plugin enable', usage='pd plugin enable <name>', min_args=1,
             summary='turn a plugin on')
    def enable(term, args):
        toggle(term, args[0], True)

    @command('pd plugin disable', usage='pd plugin disable <name>', min_args=1,
             summary='turn a plugin off')
    def disable(term, args):
        toggle(term, args[0], False)

    @command('pd reload', summary='reload plugins after editing them')
    def reload_(term, args):
        term.load_commands()
        ui.ok(f'{len(term.registry.commands)} commands ready')

    # ---- cs ---------------------------------------------------------------

    @command('cs home', aliases=('cs clear',), summary='clear the screen')
    def home(term, args):
        ui.clear()
        banner.welcome()

    @command('cs close', aliases=('cs exit', 'exit', 'quit'), summary='close KATHI')
    def close(term, args):
        term.running = False

    @command('cs passive', usage='cs passive [on|off]',
             summary='block lookups that touch the target')
    def passive(term, args):
        if args:
            if args[0] not in ('on', 'off'):
                raise UsageError()
            term.config['passive'] = args[0] == 'on'
        ui.field('passive mode', 'on' if term.config['passive'] else 'off')

    @command('cs mascot', usage=f'cs mascot [{"|".join(banner.MASCOTS)}]', summary='show KATHI')
    def mascot(term, args):
        name = args[0] if args else banner.seasonal_mascot()
        if name not in banner.MASCOTS:
            raise UsageError()
        lines = banner.mascot_lines(name)
        if not lines:
            raise KathiError('this terminal cannot draw the mascot (needs color and UTF-8)')
        print('\n'.join(lines))

    # ---- ol ---------------------------------------------------------------

    @command('ol open source', summary='source code')
    def open_source(term, args):
        print(REPO_URL)

    @command('ol version', aliases=('ol versions',), summary='all releases')
    def releases(term, args):
        print(RELEASES_URL)

    @command('ol creator', summary="the creator's channel")
    def creator(term, args):
        print(CREATOR_URL)

    # ---- si ---------------------------------------------------------------

    @command('si filesystem', aliases=('si file system',), summary='workspace overview')
    def filesystem(term, args):
        everything = list(term.files.root.rglob('*'))
        files = [p for p in everything if p.is_file() and not p.is_symlink()]
        ui.field('location', term.files.root)
        ui.field('you are in', term.files.virtual(term.files.cwd))
        ui.field('files', len(files))
        ui.field('size', f'{sum(p.stat().st_size for p in files):,} bytes')
        ui.field('cases', len(term.cases.names()))

    def show_log(term, name, args):
        try:
            count = int(args[0]) if args else 20
        except ValueError:
            raise UsageError() from None
        lines = term.logs.tail(name, count)
        for line in lines:
            print(ui.safe(line))
        if not lines:
            ui.info('nothing logged yet')

    @command('si system logs', usage='si system logs [lines]', summary='recent activity')
    def system_logs(term, args):
        show_log(term, 'system', args)

    @command('si error logs', usage='si error logs [lines]', summary='recent errors')
    def error_logs(term, args):
        show_log(term, 'error', args)

    @command('si list available info', aliases=('si list',),
             summary='what KATHI can find out')
    def available(term, args):
        lookups = sorted((c for c in term.registry.commands.values() if c.record),
                         key=lambda c: c.name)
        if not lookups:
            ui.info('no lookup plugins loaded')
            return
        ui.table(('command', 'reach', 'what you get'),
                 [(c.usage, c.contact, c.summary) for c in lookups])
