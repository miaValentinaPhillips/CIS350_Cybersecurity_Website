
"""Defines database models for the Cybersecurity Training Website."""

import flask_login
import sqlalchemy

from backend.database import db


class User(flask_login.UserMixin, db.Model):
    """Represents a registered user or administrator."""

    __tablename__ = "users"

    user_id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.Text, nullable=False, unique=True)
    email = db.Column(db.Text, nullable=False, unique=True)
    external_auth_id = db.Column(db.Text, nullable=False, unique=True)
    role = db.Column(db.Text, nullable=False, server_default="user")
    created_at = db.Column(
        db.DateTime,
        nullable=False,
        server_default=sqlalchemy.func.current_timestamp(),
    )

    attempts = db.relationship("TrainingAttempt", back_populates="user")

    __table_args__ = (
        db.CheckConstraint("role IN ('user', 'admin')"),
        {"sqlite_autoincrement": True},
    )

    @property
    def is_admin(self) -> bool:
        """Returns whether the user has administrator privileges."""
        return self.role == "admin"

    def get_id(self) -> str:
        """Returns the user's unique session identifier."""
        return str(self.user_id)


class TrainingModule(db.Model):
    """Represents a cybersecurity training module."""

    __tablename__ = "training_modules"

    module_id = db.Column(db.Integer, primary_key=True)
    module_name = db.Column(db.Text, nullable=False, unique=True)
    description = db.Column(db.Text, nullable=False)
    category = db.Column(db.Text, nullable=False)
    difficulty = db.Column(db.Text, nullable=False)
    created_at = db.Column(
        db.DateTime,
        nullable=False,
        server_default=sqlalchemy.func.current_timestamp(),
    )

    scenarios = db.relationship(
        "TrainingScenario",
        back_populates="module",
    )
    attempts = db.relationship(
        "TrainingAttempt",
        back_populates="module",
    )

    __table_args__ = (
        db.CheckConstraint(
            "difficulty IN ('beginner', 'intermediate', 'advanced')"
        ),
        db.Index("idx_modules_category", "category"),
        db.Index("idx_modules_difficulty", "difficulty"),
        {"sqlite_autoincrement": True},
    )


class TrainingScenario(db.Model):
    """Represents an individual cybersecurity training scenario."""

    __tablename__ = "training_scenarios"

    scenario_id = db.Column(db.Integer, primary_key=True)
    module_id = db.Column(
        db.Integer,
        db.ForeignKey(
            "training_modules.module_id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    prompt = db.Column(db.Text, nullable=False)
    explanation = db.Column(db.Text, nullable=False)
    is_active = db.Column(db.Integer, nullable=False, server_default="1")
    created_at = db.Column(
        db.DateTime,
        nullable=False,
        server_default=sqlalchemy.func.current_timestamp(),
    )
    updated_at = db.Column(
        db.DateTime,
        nullable=False,
        server_default=sqlalchemy.func.current_timestamp(),
        onupdate=sqlalchemy.func.current_timestamp(),
    )

    module = db.relationship(
        "TrainingModule",
        back_populates="scenarios",
    )
    answer_options = db.relationship(
        "AnswerOption",
        back_populates="scenario",
    )

    __table_args__ = (
        db.CheckConstraint("is_active IN (0, 1)"),
        db.Index("idx_scenarios_module", "module_id"),
        {"sqlite_autoincrement": True},
    )


class AnswerOption(db.Model):
    """Represents a possible answer to a training scenario."""

    __tablename__ = "answer_options"

    answer_id = db.Column(db.Integer, primary_key=True)
    scenario_id = db.Column(
        db.Integer,
        db.ForeignKey(
            "training_scenarios.scenario_id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    answer_text = db.Column(db.Text, nullable=False)
    is_correct = db.Column(
        db.Integer,
        nullable=False,
        server_default="0",
    )

    scenario = db.relationship(
        "TrainingScenario",
        back_populates="answer_options",
    )
    responses = db.relationship(
        "TrainingResponse",
        back_populates="selected_answer",
    )

    __table_args__ = (
        db.CheckConstraint("is_correct IN (0, 1)"),
        db.UniqueConstraint("scenario_id", "answer_id"),
        db.Index("idx_answers_scenario", "scenario_id"),
        db.Index(
            "idx_single_correct_answer",
            "scenario_id",
            unique=True,
            sqlite_where=sqlalchemy.text("is_correct = 1"),
        ),
        {"sqlite_autoincrement": True},
    )


class TrainingAttempt(db.Model):
    """Represents a user's attempt to complete a training module."""

    __tablename__ = "training_attempts"

    attempt_id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.user_id", ondelete="RESTRICT"),
        nullable=False,
    )
    module_id = db.Column(
        db.Integer,
        db.ForeignKey(
            "training_modules.module_id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    started_at = db.Column(
        db.DateTime,
        nullable=False,
        server_default=sqlalchemy.func.current_timestamp(),
    )
    completed_at = db.Column(db.DateTime, nullable=True)
    score = db.Column(db.Float, nullable=True)
    completion_status = db.Column(
        db.Text,
        nullable=False,
        server_default="in_progress",
    )

    user = db.relationship("User", back_populates="attempts")
    module = db.relationship("TrainingModule", back_populates="attempts")
    responses = db.relationship(
        "TrainingResponse",
        back_populates="attempt",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    __table_args__ = (
        db.CheckConstraint("score BETWEEN 0 AND 100"),
        db.CheckConstraint(
            "completion_status IN "
            "('in_progress', 'completed', 'abandoned')"
        ),
        db.CheckConstraint(
            "completion_status != 'completed' OR "
            "(completed_at IS NOT NULL AND score IS NOT NULL)"
        ),
        db.Index("idx_attempts_user", "user_id"),
        db.Index("idx_attempts_module", "module_id"),
        {"sqlite_autoincrement": True},
    )

    @property
    def is_completed(self) -> bool:
        """Returns whether the training attempt is completed."""
        return self.completion_status == "completed"


class TrainingResponse(db.Model):
    """Represents a user's submitted answer to a scenario."""

    __tablename__ = "training_responses"

    response_id = db.Column(db.Integer, primary_key=True)
    attempt_id = db.Column(
        db.Integer,
        db.ForeignKey(
            "training_attempts.attempt_id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    scenario_id = db.Column(db.Integer, nullable=False)
    selected_answer_id = db.Column(db.Integer, nullable=False)
    is_correct = db.Column(db.Integer, nullable=False)
    submitted_at = db.Column(
        db.DateTime,
        nullable=False,
        server_default=sqlalchemy.func.current_timestamp(),
    )

    attempt = db.relationship(
        "TrainingAttempt",
        back_populates="responses",
    )
    selected_answer = db.relationship(
        "AnswerOption",
        back_populates="responses",
    )

    __table_args__ = (
        db.CheckConstraint("is_correct IN (0, 1)"),
        db.UniqueConstraint("attempt_id", "scenario_id"),
        db.ForeignKeyConstraint(
            ["scenario_id", "selected_answer_id"],
            ["answer_options.scenario_id", "answer_options.answer_id"],
            ondelete="RESTRICT",
        ),
        db.Index("idx_responses_attempt", "attempt_id"),
        db.Index("idx_responses_scenario", "scenario_id"),
        {"sqlite_autoincrement": True},
    )
