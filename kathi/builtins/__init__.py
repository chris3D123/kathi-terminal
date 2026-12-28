"""The commands that ship inside KATHI. They use the same API as plugins."""
from ..plugins import PluginAPI
from . import extras, files, general

__all__ = ['register_all']


def register_all(registry):
    api = PluginAPI(registry, 'core')
    general.register(api)
    files.register(api)
    extras.register(api)
