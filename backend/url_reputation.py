"""Provides URL validation and reputation analysis using VirusTotal."""

import base64
import ipaddress
import urllib.parse

import flask
import flask_login
import requests

url_reputation_blueprint = flask.Blueprint(
    "url_reputation",
    __name__,
)

REQUEST_TIMEOUT = 10
MAX_URL_LENGTH = 2048


class URLReputationError(Exception):
    """Represents an error encountered during reputation analysis."""

    def __init__(self, message: str, status_code: int) -> None:
        """Initializes a URL reputation error."""
        super().__init__(message)
        self.status_code = status_code


class URLReputationService:
    """Provides URL validation and reputation lookup operations."""

    @staticmethod
    def init_app(app: flask.Flask) -> None:
        """Registers URL reputation routes with the application.

        Args:
            app: Flask application instance.
        """
        app.register_blueprint(url_reputation_blueprint)

    @staticmethod
    def validate_url(url: str) -> str:
        """Validates a URL before submitting a reputation lookup.

        Args:
            url: URL submitted by the user.

        Returns:
            The validated URL.

        Raises:
            TypeError: If the URL is not a string.
            ValueError: If the URL is invalid or unsupported.
        """
        if not isinstance(url, str):
            raise TypeError("URL must be a string.")

        url = url.strip()

        if not url:
            raise ValueError("URL is required.")

        if len(url) > MAX_URL_LENGTH:
            raise ValueError("URL exceeds the maximum allowed length.")

        if any(character.isspace() for character in url):
            raise ValueError("URL cannot contain whitespace.")

        if any(ord(character) < 32 for character in url):
            raise ValueError("URL contains invalid characters.")

        if "\\" in url:
            raise ValueError("URL contains invalid characters.")

        try:
            parsed_url = urllib.parse.urlsplit(url)
            hostname = parsed_url.hostname
            port = parsed_url.port

        except ValueError as error:
            raise ValueError("Invalid URL format.") from error

        if parsed_url.scheme.lower() not in ("http", "https"):
            raise ValueError("Only HTTP and HTTPS URLs are supported.")

        if not hostname:
            raise ValueError("URL must contain a valid hostname.")

        if parsed_url.username or parsed_url.password:
            raise ValueError("URLs containing credentials are prohibited.")

        if port is not None and port not in (80, 443):
            raise ValueError("Unsupported URL port.")

        hostname = hostname.lower().rstrip(".")

        if (
            hostname == "localhost"
            or hostname.endswith((".localhost", ".local", ".internal"))
        ):
            raise ValueError("Private and local URLs are prohibited.")

        try:
            address = ipaddress.ip_address(hostname)

        except ValueError:
            if "." not in hostname:
                raise ValueError("A public hostname is required.")

        else:
            if not address.is_global:
                raise ValueError(
                    "Private and reserved IP addresses are prohibited."
                )

        if parsed_url.query or parsed_url.fragment:
            raise ValueError(
                "Remove query parameters and fragments before checking."
            )

        return url

    @staticmethod
    def generate_url_id(url: str) -> str:
        """Generates the VirusTotal identifier for a URL.

        Args:
            url: Validated URL.

        Returns:
            Base64 URL-safe identifier without padding.
        """
        encoded_url = base64.urlsafe_b64encode(
            url.encode("utf-8")
        ).decode("utf-8")

        return encoded_url.rstrip("=")

    @staticmethod
    def classify_reputation(
        malicious: int,
        suspicious: int,
        harmless: int,
    ) -> str:
        """Classifies a URL using available reputation statistics.

        Args:
            malicious: Number of malicious classifications.
            suspicious: Number of suspicious classifications.
            harmless: Number of harmless classifications.

        Returns:
            Reputation classification.
        """
        if malicious > 0:
            return "malicious"

        if suspicious > 0:
            return "suspicious"

        if harmless > 0:
            return "no_threats_detected"

        return "unknown"

    @staticmethod
    def get_recommendation(classification: str) -> str:
        """Returns educational guidance for a URL classification.

        Args:
            classification: URL reputation classification.

        Returns:
            Recommended cybersecurity precautions.
        """
        recommendations = {
            "malicious": (
                "Avoid opening this URL. Security engines have "
                "identified potentially malicious activity."
            ),
            "suspicious": (
                "Exercise caution. Verify the source before "
                "interacting with this URL."
            ),
            "no_threats_detected": (
                "No threats were detected in the available report. "
                "This does not guarantee that the URL is safe."
            ),
            "unknown": (
                "Insufficient reputation information is available. "
                "Verify the source independently."
            ),
        }

        return recommendations.get(
            classification,
            recommendations["unknown"],
        )

    @staticmethod
    def check_url(url: str) -> dict:
        """Retrieves an existing URL reputation report from VirusTotal.

        Args:
            url: URL submitted for reputation analysis.

        Returns:
            A dictionary containing reputation statistics and guidance.

        Raises:
            TypeError: If the submitted URL is not a string.
            ValueError: If the submitted URL is invalid.
            URLReputationError: If the external service fails.
        """
        validated_url = URLReputationService.validate_url(url)

        api_key = flask.current_app.config.get(
            "VIRUSTOTAL_API_KEY"
        )

        api_url = flask.current_app.config.get(
            "VIRUSTOTAL_API_URL"
        )

        if not api_key or not api_url:
            raise URLReputationError(
                "URL reputation service is not configured.",
                503,
            )

        url_id = URLReputationService.generate_url_id(
            validated_url
        )

        endpoint = f"{api_url.rstrip('/')}/urls/{url_id}"

        headers = {
            "x-apikey": api_key,
            "accept": "application/json",
        }

        try:
            response = requests.get(
                endpoint,
                headers=headers,
                timeout=REQUEST_TIMEOUT,
                allow_redirects=False,
            )

        except requests.exceptions.Timeout as error:
            raise URLReputationError(
                "URL reputation request timed out.",
                504,
            ) from error

        except requests.exceptions.RequestException as error:
            raise URLReputationError(
                "Unable to contact the URL reputation service.",
                503,
            ) from error

        if response.status_code == 404:
            return {
                "url": validated_url,
                "classification": "unknown",
                "report_available": False,
                "statistics": None,
                "recommendation": (
                    URLReputationService.get_recommendation(
                        "unknown"
                    )
                ),
            }

        if response.status_code == 429:
            raise URLReputationError(
                "URL reputation request limit exceeded.",
                429,
            )

        if response.status_code in (401, 403):
            raise URLReputationError(
                "URL reputation service authentication failed.",
                503,
            )

        if response.status_code != 200:
            raise URLReputationError(
                "URL reputation service returned an error.",
                502,
            )

        try:
            payload = response.json()

            attributes = payload["data"]["attributes"]
            statistics = attributes["last_analysis_stats"]

            malicious = statistics.get("malicious", 0)
            suspicious = statistics.get("suspicious", 0)
            harmless = statistics.get("harmless", 0)
            undetected = statistics.get("undetected", 0)
            timeout = statistics.get("timeout", 0)

            counts = (
                malicious,
                suspicious,
                harmless,
                undetected,
                timeout,
            )

            if any(
                type(count) is not int or count < 0
                for count in counts
            ):
                raise ValueError("Invalid reputation statistics.")

        except (ValueError, KeyError, TypeError, AttributeError) as error:
            raise URLReputationError(
                "Invalid response from URL reputation service.",
                502,
            ) from error

        classification = (
            URLReputationService.classify_reputation(
                malicious,
                suspicious,
                harmless,
            )
        )

        return {
            "url": validated_url,
            "classification": classification,
            "report_available": True,
            "statistics": {
                "malicious": malicious,
                "suspicious": suspicious,
                "harmless": harmless,
                "undetected": undetected,
                "timeout": timeout,
            },
            "last_analysis_date": attributes.get(
                "last_analysis_date"
            ),
            "recommendation": (
                URLReputationService.get_recommendation(
                    classification
                )
            ),
        }


@url_reputation_blueprint.route(
    "/api/url-reputation",
    methods=["POST"],
)
@flask_login.login_required
def check_url_reputation():
    """Processes an authenticated URL reputation request."""
    data = flask.request.get_json(silent=True)

    if not isinstance(data, dict):
        return flask.jsonify({
            "error": "Invalid request data.",
        }), 400

    try:
        result = URLReputationService.check_url(
            data.get("url")
        )

        return flask.jsonify(result)

    except (TypeError, ValueError) as error:
        return flask.jsonify({
            "error": str(error),
        }), 400

    except URLReputationError as error:
        return flask.jsonify({
            "error": str(error),
        }), error.status_code