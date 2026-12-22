"""Run the agent's logic without a display, a screen parser server or an API key."""

import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


class FakePyAutoGUI(types.ModuleType):
    """Records every GUI call so tests can assert what the agent would have done."""

    def __init__(self):
        super().__init__("pyautogui")
        self.calls = []

    def size(self):
        return (1000, 500)

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *a, **k: self.calls.append((name, a, k))


# Installed at import time: the real pyautogui cannot even be imported on a machine without a display.
FAKE = FakePyAutoGUI()
sys.modules["pyautogui"] = FAKE


@pytest.fixture(autouse=True)
def fake_gui(monkeypatch):
    FAKE.calls.clear()
    import action_executor

    monkeypatch.setattr(action_executor.time, "sleep", lambda s: None)
    return FAKE
