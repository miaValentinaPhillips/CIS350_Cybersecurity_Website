# Getting Started: CIS350 Cybersecurity Training Website

This guide explains how to configure, run, and test the
cybersecurity training application on your local computer.

For detailed information about the application, architecture,
features, and coding standards, refer to [README.md](README.md).

## 1. Prerequisites

Before starting, make sure the following are installed:

- Python 3.13 (tested development environment)
- Git
- pip
- Visual Studio Code or another code editor

You will also need external authentication credentials to test
login and registration, and a VirusTotal API key to test the
URL reputation feature.

## 2. Open the Project

Clone the GitHub repository or open your existing local copy.

In Visual Studio Code, select File > Open Folder and open the
CIS350_Cybersecurity_Website directory.

Open a terminal from the repository root.

## 3. Create a Virtual Environment

Create an isolated Python environment for the project:

```bash
python -m venv .venv
```

Activate the environment.

### Windows PowerShell

```powershell
.\.venv\Scripts\Activate.ps1
```

### Linux, macOS, or WSL

```bash
source .venv/bin/activate
```

The terminal should display `(.venv)` when the environment
is activated.

If using Visual Studio Code, select the Python interpreter
associated with the virtual environment.

## 4. Install Dependencies

Install the required application and testing packages:

```bash
python -m pip install -r requirements.txt
```

Verify dependency compatibility:

```bash
python -m pip check
```

The expected result is:

```text
No broken requirements found.
```

## 5. Configure Environment Variables

Create a local `.env` file from `.env.example`.

### Windows PowerShell

```powershell
Copy-Item .env.example .env
```

### Linux, macOS, or WSL

```bash
cp .env.example .env
```

If a configured `.env` file already exists, do not overwrite it.

Generate a secure Flask secret key:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Open `.env` and insert the generated secret key.

The configuration should follow this structure:

```dotenv
APP_ENV=development
SECRET_KEY=

AUTH_CLIENT_ID=
AUTH_CLIENT_SECRET=
AUTH_SERVER_METADATA_URL=

VIRUSTOTAL_API_KEY=

# DATABASE_URL=
```

Fill in the authentication and VirusTotal credentials provided
for your development environment.

Authentication and URL reputation functionality will not work
fully until their respective credentials are configured.

Never commit `.env` or share actual credentials through GitHub.

## 6. Initialize the Database

Create the SQLite database tables:

```bash
python -m flask --app app init-db
```

Populate the database with the initial training content:

```bash
python -m flask --app app seed-db
```

The initial training content includes:

- 5 training modules.
- 15 training scenarios.
- 60 answer options.

The database initialization and seed commands are designed to
support repeated execution without duplicating the initial data.

## 7. Run the Website

Start the Flask development server:

```bash
python app.py
```

Open a web browser and navigate to:

```text
http://127.0.0.1:5000
```

The application should display the cybersecurity training
landing page.

Do not open the HTML templates directly from the file manager.
The application uses Flask to render templates, manage sessions,
serve static files, and communicate with the database.

To stop the development server, press Ctrl+C in the terminal.

## 8. Explore the Application

### Learner Workflow

1. Open the landing page.
2. Register or log in through the authentication provider.
3. Navigate to the training dashboard.
4. Select a training module.
5. Answer the training questions.
6. Review the feedback provided after each answer.
7. Complete the training module.
8. Review the final score and incorrect answers.
9. View overall training progress.

Unfinished training attempts can be resumed or abandoned.

### Administrator Workflow

An existing user can be promoted to administrator using:

```bash
python -m flask --app app promote-admin user@example.com
```

Replace the example email address with the registered user's
actual email address.

The administrator can then log in again to access the
administrator dashboard and manage training scenarios.

Modules with active training attempts cannot be modified
until those attempts are completed or abandoned.

## 9. Understand the Project Structure

| Location | Responsibility |
| --- | --- |
| app.py | Application initialization and entry point |
| config.py | Application configuration |
| backend/ | Backend services and database models |
| database/ | Database schema and initial training content |
| templates/ | HTML page templates |
| static/css/ | Website styling and responsive layouts |
| static/js/ | Browser interactions and API requests |
| tests/ | Automated application tests |
| requirements.txt | Python package dependencies |
| ruff.toml | Python static analysis configuration |
| .env.example | Environment configuration template |
| README.md | Comprehensive project documentation |

The application follows a three-layer architecture:

1. Presentation layer: HTML, CSS, and JavaScript.
2. Application layer: Python and Flask.
3. Data layer: SQLite and SQLAlchemy.

The frontend communicates with Flask through HTTP requests.
Flask validates requests, verifies permissions, processes
application logic, and communicates with the database.

The frontend does not directly access the database.

## 10. Run Automated Tests

Run the complete test suite:

```bash
python -m pytest -v
```

Run tests with backend coverage:

```bash
python -m pytest --cov=backend --cov-report=term-missing
```

Run Python static analysis:

```bash
python -m ruff check .
```

The automated tests use isolated test databases and mocked
external service responses where appropriate.

Live authentication and VirusTotal connectivity must be
verified separately using valid credentials.

## 11. Common Problems

### Python packages are not recognized

Make sure the virtual environment is activated and that
Visual Studio Code is using the correct Python interpreter.

Reinstall dependencies if necessary:

```bash
python -m pip install -r requirements.txt
```

### Database tables do not exist

Run the database initialization and seed commands:

```bash
python -m flask --app app init-db
python -m flask --app app seed-db
```

### Authentication is unavailable

Verify that the following environment variables contain valid
authentication provider configuration:

- AUTH_CLIENT_ID
- AUTH_CLIENT_SECRET
- AUTH_SERVER_METADATA_URL

The authentication provider must also be configured to accept
the application's callback URL.

### URL reputation is unavailable

Verify that VIRUSTOTAL_API_KEY is configured in `.env`.

The external service may also be unavailable or subject to
API rate limits.

### CSS or JavaScript changes are not visible

Save the modified file and refresh the browser.

If necessary, perform a hard refresh to clear cached assets.

### Port 5000 is already in use

Stop the other application using the port or run Flask on
a different available port:

```bash
python -m flask --app app run --port 5001
```

If using external authentication, make sure the provider
allows the callback URL for the selected port.

## 12. Before Submitting Changes

Before committing or submitting a pull request:

- Verify that the application starts successfully.
- Verify that all automated tests pass.
- Run Ruff and resolve reported violations.
- Manually test affected website functionality.
- Confirm that no credentials or generated databases are
  included in the commit.
- Update documentation if application behavior has changed.
- Review the changed files before pushing to GitHub.

For additional technical information, refer to
[README.md](README.md).