"""Importing this package registers every collector module in it."""
import importlib
import pkgutil

from src.collectors.base import COLLECTORS

for _m in pkgutil.iter_modules(__path__):
    importlib.import_module(f"{__name__}.{_m.name}")

__all__ = ["COLLECTORS"]
