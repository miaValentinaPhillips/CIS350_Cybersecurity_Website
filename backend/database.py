
"""Manages database initialization, connections, and seeding."""

import pathlib
import sqlite3

import click
import flask
import flask_sqlalchemy
import sqlalchemy
from sqlalchemy import engine
from sqlalchemy import pool


db = flask_sqlalchemy.SQLAlchemy()

BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
SCHEMA_PATH = BASE_DIR / "database" / "schema.sql"
SEED_PATH = BASE_DIR / "database" / "seed.sql"


@sqlalchemy.event.listens_for(engine.Engine, "connect")
def enable_foreign_keys(
    dbapi_connection: engine.interfaces.DBAPIConnection,
    connection_record: pool.ConnectionPoolEntry,
) -> None:
    """Enables foreign key enforcement for SQLite connections.

    Args:
        dbapi_connection: Database API connection.
        connection_record: SQLAlchemy connection record.
    """
    if isinstance(dbapi_connection, sqlite3.Connection):
        cursor = dbapi_connection.cursor()

        try:
            cursor.execute("PRAGMA foreign_keys = ON")
        finally:
            cursor.close()


class DatabaseManager:
    """Manages database initialization and application integration."""

    @staticmethod
    def init_app(app: flask.Flask) -> None:
        """Connects SQLAlchemy to the Flask application.

        Args:
            app: Flask application instance.
        """
        db.init_app(app)

        app.cli.add_command(initialize_database_command)
        app.cli.add_command(seed_database_command)

    @staticmethod
    def execute_sql_file(file_path: pathlib.Path) -> None:
        """Executes a SQL script against the SQLite database.

        Args:
            file_path: Path to the SQL script.

        Raises:
            FileNotFoundError: If the SQL script does not exist.
            RuntimeError: If the database is not SQLite.
            sqlite3.Error: If SQL execution fails.
            OSError: If the SQL script cannot be read.
        """
        if not file_path.is_file():
            raise FileNotFoundError(f"SQL file not found: {file_path}")

        if db.engine.dialect.name != "sqlite":
            raise RuntimeError("SQL script execution requires SQLite.")

        sql_script = file_path.read_text(encoding="utf-8")
        connection = db.engine.raw_connection()

        try:
            connection.driver_connection.executescript(sql_script)
            connection.commit()
        except sqlite3.Error:
            connection.rollback()
            raise
        finally:
            connection.close()

    @staticmethod
    def initialize_database() -> None:
        """Initializes database tables using the SQL schema."""
        DatabaseManager.execute_sql_file(SCHEMA_PATH)

    @staticmethod
    def seed_database() -> None:
        """Populates the database with initial training content."""
        DatabaseManager.execute_sql_file(SEED_PATH)


@click.command("init-db")
@flask.cli.with_appcontext
def initialize_database_command() -> None:
    """Initializes the database through the Flask command line."""
    DatabaseManager.initialize_database()
    click.echo("Database initialized successfully.")


@click.command("seed-db")
@flask.cli.with_appcontext
def seed_database_command() -> None:
    """Populates the database through the Flask command line."""
    DatabaseManager.seed_database()
    click.echo("Database seeded successfully.")
