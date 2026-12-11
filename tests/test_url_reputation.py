"""Tests for URL validation and reputation analysis."""

from unittest import mock

import flask
import flask_login
import pytest
import requests

from backend import url_reputation

SERVICE = url_reputation.URLReputationService
VALID_URL = "https://example.com"


@pytest.fixture
def app():
    """Creates a Flask application for URL reputation testing."""
    application = flask.Flask(__name__)

    application.config.update(
        TESTING=True,
        SECRET_KEY="testing-only",
        VIRUSTOTAL_API_KEY="test-api-key",
        VIRUSTOTAL_API_URL="https://www.virustotal.com/api/v3",
        LOGIN_DISABLED=True,
    )

    login_manager = flask_login.LoginManager()
    login_manager.init_app(application)

    @login_manager.user_loader
    def load_user(user_id):
        return None

    SERVICE.init_app(application)

    return application


@pytest.fixture
def client(app):
    """Creates a test client for API requests."""
    return app.test_client()


def make_response(status_code, payload=None):
    """Creates a mocked external HTTP response."""
    response = mock.Mock()
    response.status_code = status_code
    response.json.return_value = payload

    return response


# URL validation tests.


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com",
        "http://example.com",
        "https://example.com/path",
        "https://example.com:443",
        "http://example.com:80",
        "https://8.8.8.8",
    ],
)
def test_validate_valid_url(url):
    """Verifies that supported public URLs are accepted."""
    assert SERVICE.validate_url(url) == url


def test_validate_url_removes_whitespace():
    """Verifies that surrounding whitespace is removed."""
    assert SERVICE.validate_url(
        "  https://example.com  "
    ) == VALID_URL


@pytest.mark.parametrize(
    "url",
    [
        None,
        123,
        True,
        [],
        {},
    ],
)
def test_validate_invalid_url_type(url):
    """Verifies that non-string URLs raise TypeError."""
    with pytest.raises(TypeError, match="URL must be a string"):
        SERVICE.validate_url(url)


@pytest.mark.parametrize(
    "url",
    [
        "",
        "   ",
        "example.com",
        "ftp://example.com",
        "https://",
        "https://example.com/invalid path",
        "https://example.com/\x01",
        "https://example.com\\path",
        "https://example.com:invalid",
        "https://example.com:99999",
        "https://example.com:8080",
        "https://user:password@example.com",
        "http://localhost",
        "http://server.localhost",
        "http://server.local",
        "http://server.internal",
        "http://127.0.0.1",
        "http://192.168.1.1",
        "http://10.0.0.1",
        "http://169.254.169.254",
        "http://[::1]",
        "http://server",
        "https://example.com?token=123",
        "https://example.com#section",
        "https://example.com/" + "a" * 2048,
    ],
)
def test_validate_invalid_url(url):
    """Verifies that invalid and prohibited URLs are rejected."""
    with pytest.raises(ValueError):
        SERVICE.validate_url(url)


# URL identifier tests.


def test_generate_url_id():
    """Verifies VirusTotal URL identifier encoding."""
    result = SERVICE.generate_url_id(VALID_URL)

    assert result == "aHR0cHM6Ly9leGFtcGxlLmNvbQ"


def test_generate_url_id_removes_padding():
    """Verifies that URL identifiers contain no Base64 padding."""
    result = SERVICE.generate_url_id(VALID_URL)

    assert "=" not in result


# Reputation classification tests.


@pytest.mark.parametrize(
    "malicious,suspicious,harmless,expected",
    [
        (5, 0, 0, "malicious"),
        (1, 5, 10, "malicious"),
        (0, 3, 0, "suspicious"),
        (0, 1, 10, "suspicious"),
        (0, 0, 10, "no_threats_detected"),
        (0, 0, 0, "unknown"),
    ],
)
def test_classify_reputation(
    malicious,
    suspicious,
    harmless,
    expected,
):
    """Verifies classification and classification priority."""
    result = SERVICE.classify_reputation(
        malicious,
        suspicious,
        harmless,
    )

    assert result == expected


@pytest.mark.parametrize(
    "classification",
    [
        "malicious",
        "suspicious",
        "no_threats_detected",
        "unknown",
    ],
)
def test_get_recommendation(classification):
    """Verifies that each classification provides guidance."""
    recommendation = SERVICE.get_recommendation(classification)

    assert isinstance(recommendation, str)
    assert recommendation


def test_get_unknown_recommendation():
    """Verifies fallback guidance for unknown classifications."""
    assert SERVICE.get_recommendation(
        "invalid"
    ) == SERVICE.get_recommendation("unknown")


# External reputation service tests.


def test_check_url_success(app):
    """Verifies processing of a successful reputation report."""
    payload = {
        "data": {
            "attributes": {
                "last_analysis_stats": {
                    "malicious": 0,
                    "suspicious": 0,
                    "harmless": 10,
                    "undetected": 5,
                    "timeout": 0,
                },
                "last_analysis_date": 1700000000,
            },
        },
    }

    response = make_response(200, payload)

    with app.app_context():
        with mock.patch(
            "backend.url_reputation.requests.get",
            return_value=response,
        ) as request:
            result = SERVICE.check_url(VALID_URL)

    assert result["url"] == VALID_URL
    assert result["classification"] == "no_threats_detected"
    assert result["report_available"] is True
    assert result["statistics"]["harmless"] == 10
    assert result["statistics"]["undetected"] == 5
    assert result["last_analysis_date"] == 1700000000
    assert result["recommendation"]

    request.assert_called_once_with(
        "https://www.virustotal.com/api/v3/urls/"
        "aHR0cHM6Ly9leGFtcGxlLmNvbQ",
        headers={
            "x-apikey": "test-api-key",
            "accept": "application/json",
        },
        timeout=url_reputation.REQUEST_TIMEOUT,
        allow_redirects=False,
    )


def test_check_url_report_not_found(app):
    """Verifies behavior when no reputation report exists."""
    response = make_response(404)

    with app.app_context():
        with mock.patch(
            "backend.url_reputation.requests.get",
            return_value=response,
        ):
            result = SERVICE.check_url(VALID_URL)

    assert result["classification"] == "unknown"
    assert result["report_available"] is False
    assert result["statistics"] is None
    assert result["recommendation"]


@pytest.mark.parametrize(
    "config_key",
    [
        "VIRUSTOTAL_API_KEY",
        "VIRUSTOTAL_API_URL",
    ],
)
def test_check_url_missing_configuration(app, config_key):
    """Verifies handling of missing service configuration."""
    app.config[config_key] = None

    with app.app_context():
        with mock.patch(
            "backend.url_reputation.requests.get"
        ) as request:
            with pytest.raises(
                url_reputation.URLReputationError
            ) as error:
                SERVICE.check_url(VALID_URL)

    assert error.value.status_code == 503
    request.assert_not_called()


@pytest.mark.parametrize(
    "status_code,expected_status",
    [
        (429, 429),
        (401, 503),
        (403, 503),
        (400, 502),
        (500, 502),
    ],
)
def test_check_url_external_http_error(
    app,
    status_code,
    expected_status,
):
    """Verifies handling of external HTTP errors."""
    response = make_response(status_code)

    with app.app_context():
        with mock.patch(
            "backend.url_reputation.requests.get",
            return_value=response,
        ):
            with pytest.raises(
                url_reputation.URLReputationError
            ) as error:
                SERVICE.check_url(VALID_URL)

    assert error.value.status_code == expected_status


@pytest.mark.parametrize(
    "exception,expected_status",
    [
        (requests.exceptions.Timeout(), 504),
        (requests.exceptions.ConnectionError(), 503),
    ],
)
def test_check_url_request_error(
    app,
    exception,
    expected_status,
):
    """Verifies timeout and connection error handling."""
    with app.app_context():
        with mock.patch(
            "backend.url_reputation.requests.get",
            side_effect=exception,
        ):
            with pytest.raises(
                url_reputation.URLReputationError
            ) as error:
                SERVICE.check_url(VALID_URL)

    assert error.value.status_code == expected_status


@pytest.mark.parametrize(
    "payload",
    [
        {},
        None,
        {"data": {}},
        {"data": {"attributes": {}}},
        {
            "data": {
                "attributes": {
                    "last_analysis_stats": None,
                },
            },
        },
        {
            "data": {
                "attributes": {
                    "last_analysis_stats": {
                        "malicious": -1,
                    },
                },
            },
        },
        {
            "data": {
                "attributes": {
                    "last_analysis_stats": {
                        "malicious": "invalid",
                    },
                },
            },
        },
        {
            "data": {
                "attributes": {
                    "last_analysis_stats": {
                        "malicious": True,
                    },
                },
            },
        },
    ],
)
def test_check_url_invalid_response(app, payload):
    """Verifies rejection of malformed reputation reports."""
    response = make_response(200, payload)

    with app.app_context():
        with mock.patch(
            "backend.url_reputation.requests.get",
            return_value=response,
        ):
            with pytest.raises(
                url_reputation.URLReputationError
            ) as error:
                SERVICE.check_url(VALID_URL)

    assert error.value.status_code == 502


def test_check_url_invalid_json(app):
    """Verifies handling of invalid external JSON."""
    response = make_response(200)
    response.json.side_effect = ValueError("Invalid JSON")

    with app.app_context():
        with mock.patch(
            "backend.url_reputation.requests.get",
            return_value=response,
        ):
            with pytest.raises(
                url_reputation.URLReputationError
            ) as error:
                SERVICE.check_url(VALID_URL)

    assert error.value.status_code == 502


# URL reputation API tests.


def test_guest_url_reputation_access(app, client):
    """Verifies that unauthenticated requests are rejected."""
    app.config["LOGIN_DISABLED"] = False

    response = client.post(
        "/api/url-reputation",
        json={"url": VALID_URL},
    )

    assert response.status_code == 401


def test_url_reputation_invalid_request(client):
    """Verifies rejection of requests without JSON objects."""
    response = client.post(
        "/api/url-reputation",
        json=["invalid"],
    )

    assert response.status_code == 400
    assert "error" in response.get_json()


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"url": None},
        {"url": 123},
        {"url": ""},
        {"url": "http://localhost"},
    ],
)
def test_url_reputation_invalid_url(client, payload):
    """Verifies HTTP 400 responses for invalid URLs."""
    with mock.patch(
        "backend.url_reputation.requests.get"
    ) as request:
        response = client.post(
            "/api/url-reputation",
            json=payload,
        )

    assert response.status_code == 400
    assert "error" in response.get_json()
    request.assert_not_called()


def test_url_reputation_success(client):
    """Verifies a successful URL reputation API response."""
    payload = {
        "data": {
            "attributes": {
                "last_analysis_stats": {
                    "malicious": 2,
                    "suspicious": 0,
                    "harmless": 5,
                },
            },
        },
    }

    response = make_response(200, payload)

    with mock.patch(
        "backend.url_reputation.requests.get",
        return_value=response,
    ):
        result = client.post(
            "/api/url-reputation",
            json={"url": VALID_URL},
        )

    assert result.status_code == 200
    assert result.get_json()["classification"] == "malicious"


def test_url_reputation_service_error(client):
    """Verifies that service errors preserve HTTP status codes."""
    response = make_response(429)

    with mock.patch(
        "backend.url_reputation.requests.get",
        return_value=response,
    ):
        result = client.post(
            "/api/url-reputation",
            json={"url": VALID_URL},
        )

    assert result.status_code == 429
    assert "error" in result.get_json()