"""Database initialization and connection management."""

import sqlite3

import click
from flask import current_app, g


def get_db():
    """Get a database connection for the current request.

    Stores the connection on the Flask `g` object so it can be
    reused within the same request context.

    Returns:
        sqlite3.Connection: Active database connection.
    """
    if "db" not in g:
        g.db = sqlite3.connect(
            current_app.config["DATABASE"],
            detect_types=sqlite3.PARSE_DECLTYPES,
        )
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")

    return g.db


def close_db(e=None):
    """Close the database connection at the end of a request.

    Args:
        e: Optional exception passed by Flask teardown.
    """
    db = g.pop("db", None)

    if db is not None:
        db.close()


def init_db():
    """Initialize the database by executing the schema SQL file."""
    db = get_db()

    with current_app.open_resource("schema.sql") as f:
        db.executescript(f.read().decode("utf-8"))


@click.command("init-db")
def init_db_command():
    """Clear existing data and create new tables."""
    init_db()
    click.echo("Initialized the database.")


def init_app(app):
    """Register database teardown and CLI commands with the app.

    Args:
        app: The Flask application instance.
    """
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
