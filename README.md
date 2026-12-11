# CIS350 Cybersecurity Training Website

## Project Overview

An interactive cybersecurity training website that helps users
recognize phishing emails, suspicious links, weak passwords,
and other security threats through realistic scenarios.

The application provides interactive training modules, difficulty
levels, quizzes, scoring, progress tracking, and user accounts.
Administrators can manage training content, while learners can
complete modules and review their performance.

This project was developed for CIS 350: Software Engineering at
Grand Valley State University.

## Features

### User Authentication

- Account registration through an external authentication provider.
- Secure login using OpenID Connect.
- Session management and logout.
- Learner and administrator roles.
- Role-based access control.

### Cybersecurity Training

The application provides five initial training modules:

| Module | Difficulty |
| --- | --- |
| Phishing Awareness | Beginner |
| Password Security | Beginner |
| Suspicious URLs | Intermediate |
| Social Engineering | Intermediate |
| Malware Awareness | Advanced |

Training functionality includes:

- Interactive cybersecurity scenarios.
- Multiple-choice questions.
- Immediate answer feedback and explanations.
- Training progress tracking.
- Automatic saving of submitted answers.
- Resuming unfinished training attempts.
- Abandoning unfinished attempts.
- Final score calculation.

### Results and Progress

- Individual training results.
- Completed training history.
- Review of incorrect answers.
- Correct answer explanations.
- Average and highest scores.
- Module completion statistics.
- Overall training completion percentage.

### URL Reputation

The application integrates with the VirusTotal API to retrieve
existing reputation reports for suspicious URLs.

The application validates submitted URLs and displays available
security analysis results without directly visiting those URLs.

A reputation report does not guarantee that a URL is safe.

### Administrator Functionality

Administrators can:

- View training scenarios.
- Create new scenarios.
- Edit existing scenarios.
- Remove scenarios from active training content.
- Manage answer options and correct answers.

Historical training content is preserved to maintain the accuracy
of previously completed training results.

Administrative modifications are restricted while a module has
active training attempts.

## Technology Stack

| Component | Technology |
| --- | --- |
| Frontend | HTML, CSS, JavaScript |
| Backend | Python, Flask |
| Database | SQLite |
| Object-relational mapping | SQLAlchemy |
| Authentication | Authlib, OpenID Connect, Flask-Login |
| CSRF protection | Flask-WTF |
| URL reputation | VirusTotal API |
| Automated testing | pytest |
| Code coverage | pytest-cov |
| Static analysis | Ruff |
| Version control | Git and GitHub |

## System Architecture

The application follows a three-layer architecture.

### Presentation Layer

The presentation layer contains the HTML templates, CSS stylesheets,
and JavaScript files responsible for the user interface and
communication with the backend.

### Application Layer

The application layer contains the Flask routes and backend services
responsible for authentication, training, scoring, results,
administration, and URL reputation.

### Data Layer

The data layer uses SQLite and SQLAlchemy to manage persistent
application data, relationships, and database constraints.

## Repository Structure

```text
CIS350_Cybersecurity_Website/
├── backend/
│   ├── __init__.py
│   ├── admin.py
│   ├── auth.py
│   ├── database.py
│   ├── models.py
│   ├── results.py
│   ├── scoring.py
│   ├── training.py
│   └── url_reputation.py
├── database/
│   ├── schema.sql
│   └── seed.sql
├── static/
│   └── Frontend CSS and JavaScript files
├── templates/
│   ├── admin.html
│   ├── dashboard.html
│   ├── index.html
│   ├── login.html
│   ├── progress.html
│   ├── register.html
│   ├── results.html
│   └── training.html
├── tests/
│   ├── test_admin.py
│   ├── test_auth.py
│   ├── test_database.py
│   ├── test_integration.py
│   ├── test_results.py
│   ├── test_scoring.py
│   ├── test_training.py
│   ├── test_training_resume.py
│   └── test_url_reputation.py
├── .env.example
├── .gitignore
├── app.py
├── config.py
├── requirements.txt
├── ruff.toml
├── README.md
└── START_HERE.md
```

## Installation and Setup

### Prerequisites

- Python 3.13 (tested development environment)
- Git
- pip
- A configured OpenID Connect authentication provider
- A VirusTotal API key for URL reputation functionality

### 1. Clone the Repository

Clone the repository using its GitHub URL and navigate to the
project directory.

### 2. Create a Virtual Environment

```bash
python -m venv .venv
```

Activate the virtual environment.

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Linux, macOS, or WSL:

```bash
source .venv/bin/activate
```

### 3. Install Dependencies

```bash
python -m pip install -r requirements.txt
```

Verify that the installed dependencies are compatible:

```bash
python -m pip check
```

### 4. Configure Environment Variables

Create a local `.env` file using `.env.example`.

Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

Linux, macOS, or WSL:

```bash
cp .env.example .env
```

Generate a secure Flask secret key:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Insert the generated value into the local `.env` file.

Configure the remaining environment variables as needed.

| Variable | Description |
| --- | --- |
| APP_ENV | Application environment |
| SECRET_KEY | Flask session and CSRF secret |
| AUTH_CLIENT_ID | Authentication provider client identifier |
| AUTH_CLIENT_SECRET | Authentication provider client secret |
| AUTH_SERVER_METADATA_URL | OpenID Connect discovery URL |
| VIRUSTOTAL_API_KEY | VirusTotal API credential |
| DATABASE_URL | Optional SQLite database location |

Authentication requires valid OpenID Connect provider credentials.

URL reputation functionality requires a valid VirusTotal API key.

Never commit the `.env` file or actual credentials to GitHub.

### 5. Initialize the Database

Create the database tables:

```bash
python -m flask --app app init-db
```

Populate the database with initial training content:

```bash
python -m flask --app app seed-db
```

The initial database contains:

- 5 training modules.
- 15 training scenarios.
- 60 answer options.

### 6. Run the Application

```bash
python app.py
```

Open the following address in a web browser:

```text
http://127.0.0.1:5000
```

The development server is intended for local development and
testing, not production deployment.

## Administrator Setup

Users are initially assigned the learner role.

After a user has authenticated and an account exists, an
administrator can be assigned through the Flask command line:

```bash
python -m flask --app app promote-admin user@example.com
```

Replace the example email address with the registered user's email.

## Database Design

The database contains six primary tables.

| Table | Purpose |
| --- | --- |
| users | User accounts and roles |
| training_modules | Available training modules |
| training_scenarios | Individual training questions |
| answer_options | Available answers for each scenario |
| training_attempts | User training attempts and scores |
| training_responses | Individual submitted answers |

Database integrity is maintained through foreign keys, unique
constraints, check constraints, and transaction management.

SQLite foreign key enforcement is enabled for database connections.

## Testing

The project uses pytest for automated testing.

Run the complete test suite:

```bash
python -m pytest -v
```

Run tests with backend statement coverage:

```bash
python -m pytest --cov=backend --cov-report=term-missing
```

Run tests with branch coverage:

```bash
python -m pytest --cov=backend --cov-branch --cov-report=term-missing
```

Generate an HTML coverage report:

```bash
python -m pytest --cov=backend --cov-report=html
```

The generated report is available at:

```text
htmlcov/index.html
```

The automated tests cover:

- Authentication and authorization.
- Database initialization and seeding.
- Training attempt management.
- Training progress and resumption.
- Answer validation and scoring.
- Results and progress tracking.
- Administrator operations.
- URL reputation validation.
- API error handling.
- Database transaction rollback.
- Application integration.

External service responses are mocked where appropriate to allow
automated testing without live service credentials.

Live authentication and VirusTotal integration require separate
manual verification.

## Coding Standards

The project follows applicable Google coding conventions and uses
Ruff for automated Python static analysis.

Python conventions include:

- Four-space indentation.
- Descriptive variable and function names.
- Snake case for functions and variables.
- CapWords naming for classes.
- Uppercase naming for constants.
- Organized imports.
- Function and class documentation.
- Type annotations where appropriate.
- An 80-character line-length target.

Run static analysis:

```bash
python -m ruff check .
```

Automatically correct import organization:

```bash
python -m ruff check . --select I --fix
```

Google style guides:

- https://google.github.io/styleguide/pyguide.html
- https://google.github.io/styleguide/jsguide.html
- https://google.github.io/styleguide/htmlcssguide.html

## Security Considerations

The application incorporates the following security measures:

- External authentication through OpenID Connect.
- Role-based authorization.
- CSRF protection for state-changing requests.
- Environment-based credential management.
- User-specific access restrictions for training results.
- Input validation for submitted answers and URLs.
- SQLAlchemy-based database queries.
- Database integrity constraints.
- Secure session cookie configuration for production.
- Transaction rollback during handled database failures.

Submitted URLs are not directly visited by the application.
URL reputation information is retrieved through the VirusTotal API.

Users should not submit confidential URLs or URLs containing
sensitive information to the reputation service.

Production deployments must use HTTPS, valid credentials, and a
production-appropriate WSGI server.

## Version Control

The following files and directories should not be committed:

- Local environment files containing credentials.
- Virtual environments.
- Generated SQLite databases.
- Python cache files.
- Test cache files.
- Generated coverage reports.
- Static analysis cache files.

These exclusions are managed through `.gitignore`.

Before submitting a pull request, contributors should verify that
the application runs successfully, automated tests pass, and Ruff
reports no violations.

## Project Scope

This application is an educational cybersecurity training platform.

It is intended to help users recognize common cybersecurity threats
and develop safer decision-making practices through interactive
training.

It is not intended to replace professional cybersecurity tools,
organizational security policies, or formal security assessments.
