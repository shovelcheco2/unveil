import sys
from pathlib import Path

import pytest
from gi.repository import GLib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))


def run_until(condition, timeout=5.0):
    context = GLib.MainContext.default()
    deadline = GLib.get_monotonic_time() + int(timeout * 1_000_000)
    while not condition():
        if GLib.get_monotonic_time() > deadline:
            raise TimeoutError
        context.iteration(False)


@pytest.fixture
def wait():
    return run_until
