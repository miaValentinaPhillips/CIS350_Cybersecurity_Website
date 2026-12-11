
"""Configuration settings for the Cybersecurity Training Website."""

import os
import pathlib

import dotenv


# Load environment variables from the local .env file.
dotenv.load_dotenv()

BASE_DIR = pathlib.Path(__file__).resolve().parent


class Config:
    """Defines the application's default configuration settings."""

    # Application configuration.
    SECRET_KEY = os.getenv("SECRET_KEY")
    DEBUG = False
    TESTING = False

    # Database configuration.
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL",
        f"sqlite:///{(BASE_DIR / 'database' / 'training.db').as_posix()}",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # External authentication configuration.
    AUTH_CLIENT_ID = os.getenv("AUTH_CLIENT_ID")
    AUTH_CLIENT_SECRET = os.getenv("AUTH_CLIENT_SECRET")
    AUTH_SERVER_METADATA_URL = os.getenv("AUTH_SERVER_METADATA_URL")

    # URL reputation service configuration.
    VIRUSTOTAL_API_KEY = os.getenv("VIRUSTOTAL_API_KEY")
    VIRUSTOTAL_API_URL = "https://www.virustotal.com/api/v3"

    # Session security configuration.
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SECURE = True
    SESSION_COOKIE_SAMESITE = "Lax"

    # Form security configuration.
    WTF_CSRF_ENABLED = True


class DevelopmentConfig(Config):
    """Defines configuration settings for local development."""

    DEBUG = True
    SESSION_COOKIE_SECURE = False


class TestingConfig(Config):
    """Defines configuration settings for automated testing."""

    TESTING = True
    SECRET_KEY = "testing-only-secret-key"
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SESSION_COOKIE_SECURE = False
    WTF_CSRF_ENABLED = False


class ProductionConfig(Config):
    """Defines configuration settings for production deployment."""

    DEBUG = False
    SESSION_COOKIE_SECURE = True


def get_config() -> type[Config]:
    """Selects the application configuration from APP_ENV.

    Returns:
        The configuration class for the selected environment.

    Raises:
        RuntimeError: If APP_ENV specifies an unsupported environment.
    """
    environment = os.getenv("APP_ENV", "development").strip().lower()

    if environment == "development":
        return DevelopmentConfig

    if environment == "production":
        return ProductionConfig

    raise RuntimeError("APP_ENV must be development or production.")
