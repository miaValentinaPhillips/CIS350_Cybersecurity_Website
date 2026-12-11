
"""Main application for the CIS 350 Cybersecurity Training Website."""

import flask
import flask_wtf

import config
from backend import admin
from backend import auth
from backend import database
from backend import results
from backend import training
from backend import url_reputation


# Initialize the Flask application and load configuration.
app = flask.Flask(__name__)
app_config = config.get_config()
app.config.from_object(app_config)

# Require a secret key for session and CSRF protection.
if not app.config["SECRET_KEY"]:
    raise RuntimeError("SECRET_KEY must be configured.")

# Enable CSRF protection.
csrf = flask_wtf.CSRFProtect(app)

# Initialize the database and backend services.
database.DatabaseManager.init_app(app)
auth.AuthenticationService.init_app(app)
training.TrainingService.init_app(app)
results.ResultsService.init_app(app)
admin.AdministratorService.init_app(app)
url_reputation.URLReputationService.init_app(app)


@app.route("/")
def index() -> str:
    """Displays the website landing page."""
    return flask.render_template("index.html")


if __name__ == "__main__":
    app.run(debug=app.config["DEBUG"])
