-- Cybersecurity Training Website
-- CIS 350
-- Database schema for SQLite.

PRAGMA foreign_keys = ON;


-- ============================================================
-- USERS
-- Stores user account information and authorization roles.
-- ============================================================

CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    email TEXT NOT NULL UNIQUE,
    external_auth_id TEXT NOT NULL UNIQUE,
    role TEXT NOT NULL DEFAULT 'user'
        CHECK (role IN ('user', 'admin')),
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);


-- ============================================================
-- TRAINING MODULES
-- Stores available cybersecurity training modules.
-- ============================================================

CREATE TABLE IF NOT EXISTS training_modules (
    module_id INTEGER PRIMARY KEY AUTOINCREMENT,
    module_name TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL,
    category TEXT NOT NULL,
    difficulty TEXT NOT NULL
        CHECK (difficulty IN ('beginner', 'intermediate', 'advanced')),
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);


-- ============================================================
-- TRAINING SCENARIOS
-- Stores individual questions and cybersecurity scenarios.
-- ============================================================

CREATE TABLE IF NOT EXISTS training_scenarios (
    scenario_id INTEGER PRIMARY KEY AUTOINCREMENT,
    module_id INTEGER NOT NULL,
    prompt TEXT NOT NULL,
    explanation TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1
        CHECK (is_active IN (0, 1)),
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (module_id)
        REFERENCES training_modules (module_id)
        ON DELETE RESTRICT
);


-- ============================================================
-- ANSWER OPTIONS
-- Stores possible answers for each training scenario.
-- ============================================================

CREATE TABLE IF NOT EXISTS answer_options (
    answer_id INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_id INTEGER NOT NULL,
    answer_text TEXT NOT NULL,
    is_correct INTEGER NOT NULL DEFAULT 0
        CHECK (is_correct IN (0, 1)),

    UNIQUE (scenario_id, answer_id),

    FOREIGN KEY (scenario_id)
        REFERENCES training_scenarios (scenario_id)
        ON DELETE RESTRICT
);


-- ============================================================
-- TRAINING ATTEMPTS
-- Stores training sessions, scores, and completion status.
-- ============================================================

CREATE TABLE IF NOT EXISTS training_attempts (
    attempt_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    module_id INTEGER NOT NULL,
    started_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at DATETIME,
    score REAL CHECK (score BETWEEN 0 AND 100),
    completion_status TEXT NOT NULL DEFAULT 'in_progress'
        CHECK (
            completion_status IN (
                'in_progress',
                'completed',
                'abandoned'
            )
        ),

    CHECK (
        completion_status != 'completed'
        OR (completed_at IS NOT NULL AND score IS NOT NULL)
    ),

    FOREIGN KEY (user_id)
        REFERENCES users (user_id)
        ON DELETE RESTRICT,

    FOREIGN KEY (module_id)
        REFERENCES training_modules (module_id)
        ON DELETE RESTRICT
);


-- ============================================================
-- TRAINING RESPONSES
-- Stores submitted answers and evaluation results.
-- ============================================================

CREATE TABLE IF NOT EXISTS training_responses (
    response_id INTEGER PRIMARY KEY AUTOINCREMENT,
    attempt_id INTEGER NOT NULL,
    scenario_id INTEGER NOT NULL,
    selected_answer_id INTEGER NOT NULL,
    is_correct INTEGER NOT NULL
        CHECK (is_correct IN (0, 1)),
    submitted_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,

    UNIQUE (attempt_id, scenario_id),

    FOREIGN KEY (attempt_id)
        REFERENCES training_attempts (attempt_id)
        ON DELETE CASCADE,

    FOREIGN KEY (scenario_id, selected_answer_id)
        REFERENCES answer_options (scenario_id, answer_id)
        ON DELETE RESTRICT
);


-- ============================================================
-- INDEXES
-- Improves the performance of frequently executed queries.
-- ============================================================

CREATE INDEX IF NOT EXISTS idx_modules_category
    ON training_modules (category);

CREATE INDEX IF NOT EXISTS idx_modules_difficulty
    ON training_modules (difficulty);

CREATE INDEX IF NOT EXISTS idx_scenarios_module
    ON training_scenarios (module_id);

CREATE INDEX IF NOT EXISTS idx_answers_scenario
    ON answer_options (scenario_id);

CREATE INDEX IF NOT EXISTS idx_attempts_user
    ON training_attempts (user_id);

CREATE INDEX IF NOT EXISTS idx_attempts_module
    ON training_attempts (module_id);

CREATE INDEX IF NOT EXISTS idx_responses_attempt
    ON training_responses (attempt_id);

CREATE INDEX IF NOT EXISTS idx_responses_scenario
    ON training_responses (scenario_id);


-- ============================================================
-- CONSTRAINT INDEXES
-- Allows at most one correct answer per scenario.
-- ============================================================

CREATE UNIQUE INDEX IF NOT EXISTS idx_single_correct_answer
    ON answer_options (scenario_id)
    WHERE is_correct = 1;