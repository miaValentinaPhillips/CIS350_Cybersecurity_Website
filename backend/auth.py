
"""Manages user authentication, sessions, and authorization."""

import functools
from collections.abc import Callable
from typing import Any

import click
import flask
import flask_login
from authlib.integrations import flask_client
from sqlalchemy import exc

from backend import database
from backend import models


login_manager = flask_login.LoginManager()
oauth = flask_client.OAuth()

auth_blueprint = flask.Blueprint("auth", __name__)


class AuthenticationService:
    """Manages authentication and user account operations."""

    @staticmethod
    def init_app(app: flask.Flask) -> None:
        """Initializes authentication for the Flask application.

        Args:
            app: Flask application instance.
        """
        login_manager.init_app(app)
        login_manager.login_view = "auth.login"

        oauth.init_app(app)

        oauth.register(
            name="identity_provider",
            client_id=app.config["AUTH_CLIENT_ID"],
            client_secret=app.config["AUTH_CLIENT_SECRET"],
            server_metadata_url=app.config["AUTH_SERVER_METADATA_URL"],
            client_kwargs={
                "scope": "openid email profile",
            },
        )

        app.register_blueprint(auth_blueprint)
        app.cli.add_command(promote_admin)

    @staticmethod
    def get_user(user_id: int) -> models.User | None:
        """Retrieves a user using their internal identifier.

        Args:
            user_id: Internal user identifier.

        Returns:
            The matching user, or None if no user exists.
        """
        return database.db.session.get(models.User, user_id)

    @staticmethod
    def get_or_create_user(
        external_auth_id: str,
        username: str,
        email: str,
    ) -> models.User:
        """Retrieves or registers an externally authenticated user.

        Args:
            external_auth_id: External identity identifier.
            username: User's preferred username.
            email: User's verified email address.

        Returns:
            The authenticated user account.

        Raises:
            ValueError: If account information is invalid or conflicts
                with an existing account.
            exc.SQLAlchemyError: If a database operation fails.
        """
        if not external_auth_id or not username or not email:
            raise ValueError("Required account information is missing.")

        user = database.db.session.execute(
            database.db.select(models.User).where(
                models.User.external_auth_id == external_auth_id
            )
        ).scalar_one_or_none()

        if user is not None:
            return user

        user = models.User(
            external_auth_id=external_auth_id,
            username=username,
            email=email,
            role="user",
        )

        try:
            database.db.session.add(user)
            database.db.session.commit()
        except exc.IntegrityError as error:
            database.db.session.rollback()
            raise ValueError(
                "Account information conflicts with an existing user."
            ) from error
        except exc.SQLAlchemyError:
            database.db.session.rollback()
            raise

        return user

    @staticmethod
    def redirect_to_dashboard(user: models.User) -> flask.Response:
        """Redirects an authenticated user based on their assigned role.

        Args:
            user: Authenticated user account.

        Returns:
            A redirect response to the appropriate dashboard.
        """
        if user.is_admin:
            return flask.redirect(
                flask.url_for("admin.admin_dashboard")
            )

        return flask.redirect(flask.url_for("auth.dashboard"))


@login_manager.user_loader
def load_user(user_id: str) -> models.User | None:
    """Loads a user associated with an authenticated session.

    Args:
        user_id: User identifier stored in the session.

    Returns:
        The matching user, or None if the identifier is invalid.
    """
    try:
        return AuthenticationService.get_user(int(user_id))
    except (TypeError, ValueError):
        return None


def admin_required(
    view_function: Callable[..., Any],
) -> Callable[..., Any]:
    """Restricts a route to authenticated administrators.

    Args:
        view_function: Route function requiring administrator access.

    Returns:
        A wrapped route function that verifies administrator permissions.
    """

    @functools.wraps(view_function)
    @flask_login.login_required
    def wrapped_view(*args: Any, **kwargs: Any) -> Any:
        """Verifies permissions before executing the protected route."""
        if not flask_login.current_user.is_admin:
            flask.abort(403)

        return view_function(*args, **kwargs)

    return wrapped_view


@auth_blueprint.route("/login", methods=["GET"])
def login() -> str | flask.Response:
    """Displays the login page."""
    if flask_login.current_user.is_authenticated:
        return AuthenticationService.redirect_to_dashboard(
            flask_login.current_user
        )

    return flask.render_template("login.html")


@auth_blueprint.route("/register", methods=["GET"])
def register() -> str | flask.Response:
    """Displays the account registration page."""
    if flask_login.current_user.is_authenticated:
        return AuthenticationService.redirect_to_dashboard(
            flask_login.current_user
        )

    return flask.render_template("register.html")


@auth_blueprint.route("/auth/start", methods=["GET"])
def start_authentication() -> flask.Response:
    """Redirects the user to the external authentication provider."""
    required_settings = (
        "AUTH_CLIENT_ID",
        "AUTH_CLIENT_SECRET",
        "AUTH_SERVER_METADATA_URL",
    )

    if not all(
        flask.current_app.config.get(setting)
        for setting in required_settings
    ):
        flask.abort(503, description="Authentication is not configured.")

    redirect_uri = flask.url_for(
        "auth.authentication_callback",
        _external=True,
    )

    return oauth.identity_provider.authorize_redirect(redirect_uri)


@auth_blueprint.route("/auth/callback", methods=["GET"])
def authentication_callback() -> flask.Response:
    """Processes the external authentication response."""
    try:
        token = oauth.identity_provider.authorize_access_token()
        user_info = token.get("userinfo")

        if not user_info:
            flask.abort(401, description="Identity verification failed.")

        external_auth_id = user_info.get("sub")
        email = user_info.get("email")
        email_verified = user_info.get("email_verified")

        if not external_auth_id or not email:
            flask.abort(401, description="Account information is missing.")

        if email_verified is not True:
            flask.abort(403, description="Email verification is required.")

        username = user_info.get("preferred_username") or email

        user = AuthenticationService.get_or_create_user(
            external_auth_id=external_auth_id,
            username=username,
            email=email,
        )

        flask.session.clear()
        flask_login.login_user(user)

        return AuthenticationService.redirect_to_dashboard(user)

    except flask_client.OAuthError:
        flask.current_app.logger.warning(
            "External authentication failed."
        )
        flask.abort(401, description="Authentication failed.")

    except ValueError:
        flask.abort(409, description="Account registration failed.")

    except exc.SQLAlchemyError:
        flask.current_app.logger.error(
            "Database operation failed during authentication."
        )
        flask.abort(500, description="Unable to authenticate the user.")


@auth_blueprint.route("/logout", methods=["POST"])
@flask_login.login_required
def logout() -> flask.Response:
    """Terminates the user's authenticated application session."""
    flask_login.logout_user()
    flask.session.clear()

    return flask.redirect(flask.url_for("index"))


@auth_blueprint.route("/dashboard", methods=["GET"])
@flask_login.login_required
def dashboard() -> str | flask.Response:
    """Displays the authenticated user's dashboard."""
    if flask_login.current_user.is_admin:
        return AuthenticationService.redirect_to_dashboard(
            flask_login.current_user
        )

    return flask.render_template(
        "dashboard.html",
        user=flask_login.current_user,
    )


@click.command("promote-admin")
@click.argument("email")
@flask.cli.with_appcontext
def promote_admin(email: str) -> None:
    """Promotes an existing user to administrator.

    Args:
        email: Email address of the account to promote.

    Raises:
        click.ClickException: If the account does not exist or the
            administrator role cannot be assigned.
    """
    user = database.db.session.execute(
        database.db.select(models.User).where(
            models.User.email == email
        )
    ).scalar_one_or_none()

    if user is None:
        raise click.ClickException(
            "No account exists with that email address."
        )

    if user.is_admin:
        click.echo("This account is already an administrator.")
        return

    user.role = "admin"

    try:
        database.db.session.commit()
    except exc.SQLAlchemyError as error:
        database.db.session.rollback()
        raise click.ClickException(
            "Unable to update the user's role."
        ) from error

    click.echo(f"Successfully promoted {email} to administrator.")
