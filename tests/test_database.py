"""Tests for database initialization, connections, and seeding."""

import sqlite3
from unittest import mock

import flask
import pytest
from sqlalchemy import text

from backend import database
from backend import models

DB = database.db
MANAGER = database.DatabaseManager


@pytest.fixture
def app():
    """Creates an isolated application for database testing."""
    application = flask.Flask(__name__)

    application.config.update(
        TESTING=True,
        SECRET_KEY="testing-only",
        SQLALCHEMY_DATABASE_URI="sqlite:///:memory:",
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
    )

    MANAGER.init_app(application)

    with application.app_context():
        try:
            yield application
        finally:
            DB.session.remove()
            DB.engine.dispose()


@pytest.fixture
def runner(app):
    """Creates a Flask command line test runner."""
    return app.test_cli_runner()


def write_sql_file(tmp_path, contents):
    """Creates a temporary SQL script for testing."""
    file_path = tmp_path / "test.sql"
    file_path.write_text(contents, encoding="utf-8")

    return file_path


# Database initialization tests.


def test_init_app(app):
    """Verifies SQLAlchemy is registered with the application."""
    assert app.extensions["sqlalchemy"] is DB


def test_database_dialect(app):
    """Verifies the testing database uses SQLite."""
    assert DB.engine.dialect.name == "sqlite"


def test_database_commands_registered(app):
    """Verifies database management commands are registered."""
    assert "init-db" in app.cli.commands
    assert "seed-db" in app.cli.commands


# Foreign key enforcement tests.


def test_enable_foreign_keys():
    """Verifies foreign keys are enabled for SQLite connections."""
    connection = sqlite3.connect(":memory:")

    try:
        connection.execute("PRAGMA foreign_keys = OFF")

        database.enable_foreign_keys(connection, None)

        result = connection.execute(
            "PRAGMA foreign_keys"
        ).fetchone()

        assert result[0] == 1

    finally:
        connection.close()


def test_enable_foreign_keys_non_sqlite():
    """Verifies non-SQLite connections are ignored."""
    connection = mock.Mock()

    database.enable_foreign_keys(connection, None)

    connection.cursor.assert_not_called()


def test_foreign_keys_enabled_automatically(app):
    """Verifies SQLAlchemy connections enforce foreign keys."""
    with DB.engine.connect() as connection:
        result = connection.execute(
            text("PRAGMA foreign_keys")
        ).scalar_one()

    assert result == 1


def test_foreign_key_constraint_enforced(app):
    """Verifies invalid foreign key references are rejected."""
    connection = DB.engine.raw_connection()

    try:
        connection.driver_connection.executescript(
            """
            CREATE TABLE parent (
                id INTEGER PRIMARY KEY
            );

            CREATE TABLE child (
                id INTEGER PRIMARY KEY,
                parent_id INTEGER NOT NULL,
                FOREIGN KEY (parent_id) REFERENCES parent(id)
            );
            """
        )

        with pytest.raises(sqlite3.IntegrityError):
            connection.driver_connection.execute(
                "INSERT INTO child VALUES (1, 999)"
            )

        connection.rollback()

    finally:
        connection.close()


# SQL script execution tests.


def test_execute_sql_file(app, tmp_path):
    """Verifies SQL scripts create and populate database tables."""
    file_path = write_sql_file(
        tmp_path,
        """
        CREATE TABLE example (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL
        );

        INSERT INTO example VALUES (1, 'Test record');
        """,
    )

    MANAGER.execute_sql_file(file_path)

    with DB.engine.connect() as connection:
        result = connection.execute(
            text("SELECT name FROM example WHERE id = 1")
        ).scalar_one()

    assert result == "Test record"


def test_execute_sql_file_multiple_statements(app, tmp_path):
    """Verifies scripts containing multiple statements execute."""
    file_path = write_sql_file(
        tmp_path,
        """
        CREATE TABLE example (
            id INTEGER PRIMARY KEY,
            value INTEGER
        );

        INSERT INTO example VALUES (1, 10);
        INSERT INTO example VALUES (2, 20);
        INSERT INTO example VALUES (3, 30);
        """,
    )

    MANAGER.execute_sql_file(file_path)

    with DB.engine.connect() as connection:
        result = connection.execute(
            text("SELECT SUM(value) FROM example")
        ).scalar_one()

    assert result == 60


def test_execute_sql_file_empty(app, tmp_path):
    """Verifies an empty SQL script can be executed."""
    file_path = write_sql_file(tmp_path, "")

    MANAGER.execute_sql_file(file_path)


def test_execute_sql_file_missing(app, tmp_path):
    """Verifies missing SQL files raise FileNotFoundError."""
    file_path = tmp_path / "missing.sql"

    with pytest.raises(
        FileNotFoundError,
        match="SQL file not found",
    ):
        MANAGER.execute_sql_file(file_path)


def test_execute_sql_file_directory(app, tmp_path):
    """Verifies directories cannot be executed as SQL files."""
    with pytest.raises(
        FileNotFoundError,
        match="SQL file not found",
    ):
        MANAGER.execute_sql_file(tmp_path)


def test_execute_sql_file_non_sqlite(app, tmp_path):
    """Verifies SQL script execution requires SQLite."""
    file_path = write_sql_file(
        tmp_path,
        "SELECT 1;",
    )

    with mock.patch.object(
        DB.engine.dialect,
        "name",
        "postgresql",
    ):
        with pytest.raises(
            RuntimeError,
            match="SQL script execution requires SQLite",
        ):
            MANAGER.execute_sql_file(file_path)


def test_execute_sql_file_read_error(app, tmp_path):
    """Verifies file reading errors are propagated."""
    file_path = write_sql_file(
        tmp_path,
        "SELECT 1;",
    )

    with mock.patch.object(
        type(file_path),
        "read_text",
        side_effect=OSError("Unable to read SQL file"),
    ):
        with pytest.raises(
            OSError,
            match="Unable to read SQL file",
        ):
            MANAGER.execute_sql_file(file_path)


def test_execute_sql_file_invalid_sql(app, tmp_path):
    """Verifies invalid SQL raises a database exception."""
    file_path = write_sql_file(
        tmp_path,
        "THIS IS NOT VALID SQL;",
    )

    with pytest.raises(sqlite3.Error):
        MANAGER.execute_sql_file(file_path)


def test_execute_sql_file_rollback(app, tmp_path):
    """Verifies failed transactional scripts are rolled back."""
    with DB.engine.begin() as connection:
        connection.execute(
            text(
                """
                CREATE TABLE example (
                    id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL
                )
                """
            )
        )

    file_path = write_sql_file(
        tmp_path,
        """
        BEGIN TRANSACTION;

        INSERT INTO example VALUES (1, 'First record');
        INSERT INTO example VALUES (1, 'Duplicate record');

        COMMIT;
        """,
    )

    with pytest.raises(sqlite3.IntegrityError):
        MANAGER.execute_sql_file(file_path)

    with DB.engine.connect() as connection:
        count = connection.execute(
            text("SELECT COUNT(*) FROM example")
        ).scalar_one()

    assert count == 0


def test_execute_sql_file_commit(app, tmp_path):
    """Verifies successful scripts commit their changes."""
    file_path = write_sql_file(
        tmp_path,
        "SELECT 1;",
    )

    connection = mock.Mock()

    with mock.patch.object(
        DB.engine,
        "raw_connection",
        return_value=connection,
    ):
        MANAGER.execute_sql_file(file_path)

    connection.driver_connection.executescript.assert_called_once_with(
        "SELECT 1;"
    )

    connection.commit.assert_called_once()
    connection.rollback.assert_not_called()
    connection.close.assert_called_once()


def test_execute_sql_file_error_cleanup(app, tmp_path):
    """Verifies failed scripts roll back and release connections."""
    file_path = write_sql_file(
        tmp_path,
        "INVALID SQL;",
    )

    connection = mock.Mock()

    connection.driver_connection.executescript.side_effect = (
        sqlite3.OperationalError("SQL execution failed")
    )

    with mock.patch.object(
        DB.engine,
        "raw_connection",
        return_value=connection,
    ):
        with pytest.raises(
            sqlite3.OperationalError,
            match="SQL execution failed",
        ):
            MANAGER.execute_sql_file(file_path)

    connection.commit.assert_not_called()
    connection.rollback.assert_called_once()
    connection.close.assert_called_once()


def test_execute_sql_file_commit_failure(app, tmp_path):
    """Verifies failed commits roll back and release connections."""
    file_path = write_sql_file(
        tmp_path,
        "SELECT 1;",
    )

    connection = mock.Mock()

    connection.commit.side_effect = sqlite3.OperationalError(
        "Commit failed"
    )

    with mock.patch.object(
        DB.engine,
        "raw_connection",
        return_value=connection,
    ):
        with pytest.raises(
            sqlite3.OperationalError,
            match="Commit failed",
        ):
            MANAGER.execute_sql_file(file_path)

    connection.rollback.assert_called_once()
    connection.close.assert_called_once()


# Database schema tests.


def test_initialize_database(app):
    """Verifies the SQL schema creates all required tables."""
    MANAGER.initialize_database()

    with DB.engine.connect() as connection:
        table_names = connection.execute(
            text(
                """
                SELECT name
                FROM sqlite_master
                WHERE type = 'table'
                """
            )
        ).scalars().all()

    expected_tables = {
        "users",
        "training_modules",
        "training_scenarios",
        "answer_options",
        "training_attempts",
        "training_responses",
    }

    assert expected_tables.issubset(set(table_names))


def test_initialize_database_repeated(app):
    """Verifies repeated initialization does not fail."""
    MANAGER.initialize_database()
    MANAGER.initialize_database()

    with DB.engine.connect() as connection:
        count = connection.execute(
            text(
                """
                SELECT COUNT(*)
                FROM sqlite_master
                WHERE type = 'table'
                AND name = 'users'
                """
            )
        ).scalar_one()

    assert count == 1


def test_initialize_database_uses_schema_path():
    """Verifies initialization uses the configured schema file."""
    with mock.patch.object(
        MANAGER,
        "execute_sql_file",
    ) as execute:
        MANAGER.initialize_database()

    execute.assert_called_once_with(database.SCHEMA_PATH)


# Database seeding tests.


def test_seed_database_uses_seed_path():
    """Verifies seeding uses the configured seed file."""
    with mock.patch.object(
        MANAGER,
        "execute_sql_file",
    ) as execute:
        MANAGER.seed_database()

    execute.assert_called_once_with(database.SEED_PATH)


def test_seed_database(app):
    """Verifies the seed script populates training content."""
    MANAGER.initialize_database()
    MANAGER.seed_database()

    modules = DB.session.execute(
        DB.select(models.TrainingModule)
    ).scalars().all()

    scenarios = DB.session.execute(
        DB.select(models.TrainingScenario)
    ).scalars().all()

    answers = DB.session.execute(
        DB.select(models.AnswerOption)
    ).scalars().all()

    assert len(modules) == 5
    assert len(scenarios) == 15
    assert len(answers) == 60


def test_seed_database_correct_answers(app):
    """Verifies every seeded scenario has one correct answer."""
    MANAGER.initialize_database()
    MANAGER.seed_database()

    scenarios = DB.session.execute(
        DB.select(models.TrainingScenario)
    ).scalars().all()

    assert len(scenarios) == 15

    for scenario in scenarios:
        correct_answers = [
            answer
            for answer in scenario.answer_options
            if answer.is_correct == 1
        ]

        assert len(scenario.answer_options) == 4
        assert len(correct_answers) == 1


def test_seed_database_repeated(app):
    """Verifies repeated seeding does not duplicate records."""
    MANAGER.initialize_database()
    MANAGER.seed_database()
    MANAGER.seed_database()

    modules = DB.session.execute(
        DB.select(models.TrainingModule)
    ).scalars().all()

    scenarios = DB.session.execute(
        DB.select(models.TrainingScenario)
    ).scalars().all()

    answers = DB.session.execute(
        DB.select(models.AnswerOption)
    ).scalars().all()

    assert len(modules) == 5
    assert len(scenarios) == 15
    assert len(answers) == 60


def test_seed_database_foreign_key_integrity(app):
    """Verifies seeded records have valid foreign key references."""
    MANAGER.initialize_database()
    MANAGER.seed_database()

    with DB.engine.connect() as connection:
        violations = connection.execute(
            text("PRAGMA foreign_key_check")
        ).all()

    assert violations == []


# Flask command line tests.


def test_initialize_database_command(runner):
    """Verifies the initialization command succeeds."""
    result = runner.invoke(args=["init-db"])

    assert result.exit_code == 0
    assert "Database initialized successfully." in result.output


def test_seed_database_command(runner):
    """Verifies the database seeding command succeeds."""
    initialize_result = runner.invoke(args=["init-db"])

    assert initialize_result.exit_code == 0

    seed_result = runner.invoke(args=["seed-db"])

    assert seed_result.exit_code == 0
    assert "Database seeded successfully." in seed_result.output


def test_initialize_database_command_failure(runner):
    """Verifies initialization failures are reported."""
    with mock.patch.object(
        MANAGER,
        "initialize_database",
        side_effect=sqlite3.OperationalError(
            "Initialization failed"
        ),
    ):
        result = runner.invoke(args=["init-db"])

    assert result.exit_code != 0
    assert isinstance(result.exception, sqlite3.OperationalError)
    assert "Database initialized successfully." not in result.output


def test_seed_database_command_failure(runner):
    """Verifies seeding failures are reported."""
    with mock.patch.object(
        MANAGER,
        "seed_database",
        side_effect=sqlite3.OperationalError("Seeding failed"),
    ):
        result = runner.invoke(args=["seed-db"])

    assert result.exit_code != 0
    assert isinstance(result.exception, sqlite3.OperationalError)
    assert "Database seeded successfully." not in result.output