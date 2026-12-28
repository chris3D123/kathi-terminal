"""The list of every command KATHI knows, built-in or from a plugin."""
from dataclasses import dataclass
from typing import Callable

# offline = stays on your machine
# passive = asks a third-party service, the target never hears from you
# active  = connects to the target itself
CONTACT_LEVELS = ('offline', 'passive', 'active')

MAX_WORDS = 4


@dataclass
class Command:
    name: str
    handler: Callable
    plugin: str
    summary: str = ''
    usage: str = ''
    aliases: tuple = ()
    contact: str = 'offline'
    min_args: int = 0
    raw: bool = False        # handler gets the rest of the line as one string
    redirect: bool = True    # allows "command > file.txt"
    record: bool = False     # output is saved to the open case
    files: bool = False      # tab completes file names
    secret: bool = False     # arguments are never logged

    def __post_init__(self):
        self.name = ' '.join(self.name.lower().split())
        self.aliases = tuple(' '.join(a.lower().split()) for a in self.aliases)
        if not 0 < len(self.name.split()) <= MAX_WORDS:
            raise ValueError(f'command names are 1 to {MAX_WORDS} words')
        self.usage = self.usage or self.name
        if self.contact not in CONTACT_LEVELS:
            raise ValueError(f'contact must be one of {CONTACT_LEVELS}')

    @property
    def group(self):
        return self.name.split()[0]


class Registry:
    def __init__(self):
        self.commands = {}   # name -> Command
        self._lookup = {}    # name or alias -> Command
        self.checks = {}     # service name -> (plugin, function), used by si doctor

    def add(self, command):
        keys = (command.name, *command.aliases)
        for key in keys:
            if key in self._lookup:
                owner = self._lookup[key].plugin
                raise ValueError(f'command "{key}" already belongs to {owner}')
        self.commands[command.name] = command
        for key in keys:
            self._lookup[key] = command

    def add_check(self, name, function, plugin):
        if name in self.checks:
            raise ValueError(f'check "{name}" already exists')
        self.checks[name] = (plugin, function)

    def remove_plugin(self, plugin):
        self.checks = {k: v for k, v in self.checks.items() if v[0] != plugin}
        self.commands = {k: c for k, c in self.commands.items() if c.plugin != plugin}
        self._lookup = {k: c for k, c in self._lookup.items() if c.plugin != plugin}

    def find(self, words):
        """Longest match wins, so "pd help advanced" beats "pd help"."""
        words = [w.lower() for w in words[:MAX_WORDS]]
        for size in range(len(words), 0, -1):
            command = self._lookup.get(' '.join(words[:size]))
            if command:
                return command, size
        return None, 0

    def keys(self):
        return sorted(self._lookup)
