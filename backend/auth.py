"""Manages user authentication, sessions, and authorization."""

import functools

import flask
import flask_login
from authlib.integrations import flask_client
from sqlalchemy import exc

from backend import database
from backend import models

import click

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
            server_metadata_url=app.config[
                "AUTH_SERVER_METADATA_URL"
            ],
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

        return user

    @staticmethod
    def redirect_to_dashboard(user):
        """Redirects an authenticated user based on their assigned role."""
        if user.is_admin:
            return flask.redirect(
                flask.url_for("admin.admin_dashboard")
            )

        return flask.redirect(
            flask.url_for("auth.dashboard")
        )


@login_manager.user_loader
def load_user(user_id: str) -> models.User | None:
    """Loads a user associated with an authenticated session."""
    try:
        return AuthenticationService.get_user(int(user_id))
    except (TypeError, ValueError):
        return None


def admin_required(view_function):
    """Restricts a route to authenticated administrators."""

    @functools.wraps(view_function)
    @flask_login.login_required
    def wrapped_view(*args, **kwargs):
        """Verifies administrator permissions before executing a route."""
        if not flask_login.current_user.is_admin:
            flask.abort(403)

        return view_function(*args, **kwargs)

    return wrapped_view


@auth_blueprint.route("/login", methods=["GET"])
def login():
    """Displays the login page."""
    if flask_login.current_user.is_authenticated:
        return AuthenticationService.redirect_to_dashboard(
            flask_login.current_user
        )

    return flask.render_template("login.html")


@auth_blueprint.route("/register", methods=["GET"])
def register():
    """Displays the account registration page."""
    if flask_login.current_user.is_authenticated:
        return AuthenticationService.redirect_to_dashboard(
            flask_login.current_user
        )

    return flask.render_template("register.html")


@auth_blueprint.route("/auth/start", methods=["GET"])
def start_authentication():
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
def authentication_callback():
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

        username = (
            user_info.get("preferred_username")
            or email
        )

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


@auth_blueprint.route("/logout", methods=["POST"])
@flask_login.login_required
def logout():
    """Terminates the user's authenticated application session."""
    flask_login.logout_user()
    flask.session.clear()

    return flask.redirect(flask.url_for("index"))


@auth_blueprint.route("/dashboard", methods=["GET"])
@flask_login.login_required
def dashboard():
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
def promote_admin(email):
    """Promotes an existing user to administrator."""

    user = models.User.query.filter_by(email=email).first()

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
    except exc.SQLAlchemyError:
        database.db.session.rollback()
        raise click.ClickException(
            "Unable to update the user's role."
        )

    click.echo(f"Successfully promoted {email} to administrator.")