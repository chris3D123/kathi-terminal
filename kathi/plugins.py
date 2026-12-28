"""Loads plugins. A plugin has a register(kathi) function and is either:

    name.py              one file
    name/__init__.py     a folder, which may hold more files and folders.
                         Import them relatively: "from .lookups import dns"

Plugins are ordinary Python and can do anything you can, so only install ones
you have read or trust.
"""
import importlib.abc
import importlib.machinery
import importlib.util
import re
import sys
import traceback
import types
from dataclasses import dataclass
from pathlib import Path

from .registry import Command

BUNDLED = Path(__file__).resolve().parent.parent / 'plugins'
PLUGIN_NAME = re.compile(r'^[a-z][a-z0-9_]{1,30}$')
MODULE_PREFIX = 'kathi_plugin_'

TEMPLATE = '''"""My KATHI plugin."""
from kathi import ui

DESCRIPTION = 'says hello'


def register(kathi):
    @kathi.command('{name} hello', usage='{name} hello [who]', summary='say hello')
    def hello(ctx, args):
        ui.field('hello', args[0] if args else 'world')
'''

# the two files "pd plugin new <name> folder" makes
FOLDER_TEMPLATE = {
    '__init__.py': '''"""My KATHI plugin."""
from kathi import ui

from .greeting import greet

DESCRIPTION = 'says hello'


def register(kathi):
    @kathi.command('{name} hello', usage='{name} hello [who]', summary='say hello')
    def hello(ctx, args):
        ui.field('hello', greet(args))
''',
    'greeting.py': '''"""A second file. __init__.py imports it with "from .greeting import greet"."""


def greet(args):
    return args[0] if args else 'world'
''',
}


@dataclass
class PluginInfo:
    name: str
    path: Path
    status: str = 'loaded'   # loaded, disabled or failed
    description: str = ''
    commands: int = 0


class PluginAPI:
    """What register() receives."""

    def __init__(self, registry, plugin):
        self.registry = registry
        self.plugin = plugin

    def check(self, name):
        """A test for "si doctor". Raise KathiError on failure."""
        def decorator(function):
            self.registry.add_check(name, function, self.plugin)
            return function
        return decorator

    def command(self, name, **options):
        def decorator(handler):
            self.registry.add(Command(name=name, handler=handler, plugin=self.plugin, **options))
            return handler
        return decorator


class _SourceLoader(importlib.machinery.SourceFileLoader):
    """Always compiles the file as it is now: no __pycache__, nothing stale."""

    def get_code(self, fullname):
        path = self.get_filename(fullname)
        return compile(self.get_data(path), path, 'exec', dont_inherit=True)


def _package_spec(name, folder):
    init = folder / '__init__.py'
    return importlib.util.spec_from_file_location(
        name, init, loader=_SourceLoader(name, str(init)),
        submodule_search_locations=[str(folder)])


class _PluginFinder(importlib.abc.MetaPathFinder):
    """Finds the files and folders inside a folder plugin."""

    def find_spec(self, fullname, path, target=None):
        if not fullname.startswith(MODULE_PREFIX) or path is None:
            return None
        stem = fullname.rpartition('.')[2]
        for parent in path:
            folder = Path(parent) / stem
            file = Path(parent) / f'{stem}.py'
            if (folder / '__init__.py').is_file():
                return _package_spec(fullname, folder)
            if file.is_file():
                return importlib.util.spec_from_file_location(
                    fullname, file, loader=_SourceLoader(fullname, str(file)))
            if folder.is_dir():          # a subfolder without __init__.py
                spec = importlib.machinery.ModuleSpec(fullname, None, is_package=True)
                spec.submodule_search_locations = [str(folder)]
                return spec
        return None


sys.meta_path.insert(0, _PluginFinder())


def _forget(name):
    """Drops a folder plugin's modules so the next load reads the files again."""
    root = MODULE_PREFIX + name
    for key in [k for k in sys.modules if k == root or k.startswith(root + '.')]:
        del sys.modules[key]


def _import_file(name, path):
    module = types.ModuleType(MODULE_PREFIX + name)
    module.__file__ = str(path)
    exec(compile(path.read_bytes(), str(path), 'exec'), module.__dict__)
    return module


def _import_folder(name, folder):
    if not name.isidentifier():
        raise ImportError(f'rename the folder "{name}": use only letters, numbers and _')
    if not (folder / '__init__.py').is_file():
        raise ImportError(f'{folder} has no __init__.py')
    spec = _package_spec(MODULE_PREFIX + name, folder)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module      # needed for relative imports
    spec.loader.exec_module(module)
    return module


def _plugins_in(folder):
    """(name, path) for every plugin in a folder: .py files, then subfolders."""
    paths = [p for p in sorted(folder.iterdir()) if not p.name.startswith(('_', '.'))]
    files = [p for p in paths if p.suffix == '.py' and p.is_file()]
    names = {p.stem for p in files}
    for path in files:
        yield path.stem, path
    for path in paths:
        if not path.is_dir() or not any(path.glob('*.py')):   # just data
            continue
        if path.name in names and not (path / '__init__.py').is_file():
            continue                     # helper files belonging to name.py
        yield path.name, path


def load_all(registry, folders, disabled, logs):
    found = {}
    for folder in folders:
        if not folder.is_dir():
            continue
        for name, path in _plugins_in(folder):
            info = PluginInfo(name, path)
            if name in found:
                logs.error(f'plugin {path} skipped: a plugin called {name} is already loaded')
                continue
            found[name] = info
            _forget(name)
            if name in disabled:
                info.status = 'disabled'
                continue
            tag = f'plugin:{name}'
            try:
                load = _import_folder if path.is_dir() else _import_file
                module = load(name, path)
                module.register(PluginAPI(registry, tag))
                info.description = str(getattr(module, 'DESCRIPTION', ''))
                info.commands = sum(c.plugin == tag for c in registry.commands.values())
                logs.system(f'plugin loaded: {name} ({info.commands} commands)')
            except (Exception, SystemExit):
                registry.remove_plugin(tag)      # no half-loaded plugins
                _forget(name)
                info.status = 'failed'
                logs.error(f'plugin {name} failed to load\n{traceback.format_exc()}')
    return found
