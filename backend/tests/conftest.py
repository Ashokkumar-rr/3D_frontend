"""Shared test fixtures for the 3D Build View backend tests."""

import os
import tempfile

import pytest

from backend import create_app
from backend.db import get_db, init_db


@pytest.fixture
def app():
    """Create and configure a test application instance.

    Uses a temporary file for the SQLite database so each test
    session starts with a clean state. The database is initialized
    with the schema before yielding, and the temp file is cleaned
    up after the test session completes.
    """
    db_fd, db_path = tempfile.mkstemp()

    app = create_app(
        test_config={
            "TESTING": True,
            "DATABASE": db_path,
            "UPLOAD_FOLDER": tempfile.mkdtemp(),
            "MODEL_FOLDER": tempfile.mkdtemp(),
        }
    )

    with app.app_context():
        init_db()

    yield app

    os.close(db_fd)
    os.unlink(db_path)


@pytest.fixture
def client(app):
    """Provide a Flask test client for making HTTP requests."""
    return app.test_client()


@pytest.fixture
def runner(app):
    """Provide a Flask CLI test runner for testing CLI commands."""
    return app.test_cli_runner()


@pytest.fixture
def db_connection(app):
    """Provide a direct database connection within the app context.

    Useful for setting up test data or verifying database state
    directly during tests.
    """
    with app.app_context():
        yield get_db()
