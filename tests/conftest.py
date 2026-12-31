import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from PySide6.QtCore import QElapsedTimer
from PySide6.QtWidgets import QApplication


@pytest.fixture(scope="session")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def wait_for(app):
    """Run the interface until a condition holds, or fail after a few seconds."""

    def wait(condition, timeout_ms=5000):
        timer = QElapsedTimer()
        timer.start()
        while not condition():
            assert timer.elapsed() < timeout_ms, "timed out"
            app.processEvents()

    return wait
