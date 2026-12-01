-- Cybersecurity Training Website
-- CIS 350
-- Initial database seed data for development and testing.

PRAGMA foreign_keys = ON;

BEGIN TRANSACTION;


-- ============================================================
-- TRAINING MODULES
-- ============================================================

INSERT OR IGNORE INTO training_modules (
    module_id,
    module_name,
    description,
    category,
    difficulty
)
VALUES
    (
        1,
        'Phishing Awareness',
        'Learn to identify suspicious and fraudulent emails.',
        'phishing',
        'beginner'
    ),
    (
        2,
        'Password Security',
        'Learn to create and maintain secure passwords.',
        'passwords',
        'beginner'
    ),
    (
        3,
        'Suspicious URLs',
        'Learn to recognize potentially malicious website links.',
        'url_security',
        'intermediate'
    ),
    (
        4,
        'Social Engineering',
        'Recognize attempts to manipulate users into sharing data.',
        'social_engineering',
        'intermediate'
    ),
    (
        5,
        'Malware Awareness',
        'Identify common malware threats and unsafe downloads.',
        'malware',
        'advanced'
    );


-- ============================================================
-- PHISHING AWARENESS SCENARIOS
-- ============================================================

INSERT OR IGNORE INTO training_scenarios (
    scenario_id,
    module_id,
    prompt,
    explanation
)
VALUES
    (
        1,
        1,
        'You receive an email claiming your account will be locked
        unless you immediately provide your password. What should
        you do?',
        'Legitimate organizations generally do not request
        passwords through email. Report the suspicious message
        and verify the request through an official channel.'
    ),
    (
        2,
        1,
        'An email appears to come from your bank, but the sender
        address uses an unfamiliar domain. What does this suggest?',
        'An unfamiliar sender domain may indicate impersonation
        or a phishing attempt.'
    ),
    (
        3,
        1,
        'An unexpected email contains an attachment claiming to
        be an unpaid invoice. What is the safest response?',
        'Unexpected attachments may contain malware. Verify the
        sender independently before opening the attachment.'
    );


-- ============================================================
-- PASSWORD SECURITY SCENARIOS
-- ============================================================

INSERT OR IGNORE INTO training_scenarios (
    scenario_id,
    module_id,
    prompt,
    explanation
)
VALUES
    (
        4,
        2,
        'Which password is the strongest option?',
        'Long, unpredictable, and unique passwords are generally
        more resistant to password guessing attacks.'
    ),
    (
        5,
        2,
        'Why should you avoid using the same password across
        multiple accounts?',
        'If one account is compromised, attackers may attempt
        to reuse the stolen credentials on other websites.'
    ),
    (
        6,
        2,
        'What is the primary purpose of multifactor authentication?',
        'Multifactor authentication requires additional evidence
        of identity beyond a password.'
    );


-- ============================================================
-- SUSPICIOUS URL SCENARIOS
-- ============================================================

INSERT OR IGNORE INTO training_scenarios (
    scenario_id,
    module_id,
    prompt,
    explanation
)
VALUES
    (
        7,
        3,
        'You expect to visit example.com, but an email directs
        you to example-login.invalid. What should you do?',
        'Attackers may use similar-looking domain names to
        impersonate legitimate organizations.'
    ),
    (
        8,
        3,
        'Does HTTPS guarantee that a website is trustworthy?',
        'HTTPS encrypts communication with a website, but
        malicious websites can also use HTTPS.'
    ),
    (
        9,
        3,
        'You receive an unexpected shortened URL through a
        text message. What is the safest response?',
        'Shortened URLs can conceal their destinations.
        Verify the message before interacting with the link.'
    );


-- ============================================================
-- SOCIAL ENGINEERING SCENARIOS
-- ============================================================

INSERT OR IGNORE INTO training_scenarios (
    scenario_id,
    module_id,
    prompt,
    explanation
)
VALUES
    (
        10,
        4,
        'Someone claiming to work for technical support calls
        and requests your account password. What should you do?',
        'Verify the identity of the caller through official
        channels and never disclose your password.'
    ),
    (
        11,
        4,
        'An individual without an access badge asks you to hold
        open a restricted office door. What should you do?',
        'Allowing unauthorized individuals into restricted
        areas can compromise physical security.'
    ),
    (
        12,
        4,
        'A message claiming to be from your supervisor requests
        an urgent transfer of confidential information.
        What should you do?',
        'Urgency and authority are common social engineering
        techniques. Independently verify unusual requests.'
    );


-- ============================================================
-- MALWARE AWARENESS SCENARIOS
-- ============================================================

INSERT OR IGNORE INTO training_scenarios (
    scenario_id,
    module_id,
    prompt,
    explanation
)
VALUES
    (
        13,
        5,
        'A website displays a warning claiming your computer
        is infected and asks you to download a repair tool.
        What should you do?',
        'Fake security warnings may attempt to convince users
        to install malicious software.'
    ),
    (
        14,
        5,
        'You find an unknown USB drive in a public area.
        What is the safest action?',
        'Unknown USB devices may contain malware or malicious
        hardware. Follow organizational security procedures.'
    ),
    (
        15,
        5,
        'Your files suddenly become inaccessible and a message
        demands payment to restore them. What should you do?',
        'This may indicate ransomware. Isolate the affected
        device from the network and notify security personnel.'
    );


-- ============================================================
-- ANSWER OPTIONS
-- is_correct: 1 = correct, 0 = incorrect
-- ============================================================

INSERT OR IGNORE INTO answer_options (
    answer_id,
    scenario_id,
    answer_text,
    is_correct
)
VALUES

    -- Scenario 1
    (1, 1, 'Reply with your password.', 0),
    (2, 1, 'Report and independently verify the email.', 1),
    (3, 1, 'Click the link immediately.', 0),
    (4, 1, 'Forward the email to coworkers.', 0),

    -- Scenario 2
    (5, 2, 'The email is definitely legitimate.', 0),
    (6, 2, 'The bank has changed its logo.', 0),
    (7, 2, 'The email may be a phishing attempt.', 1),
    (8, 2, 'The email must be opened immediately.', 0),

    -- Scenario 3
    (9, 3, 'Verify the sender before opening it.', 1),
    (10, 3, 'Download the attachment immediately.', 0),
    (11, 3, 'Disable antivirus protection.', 0),
    (12, 3, 'Forward the attachment to everyone.', 0),

    -- Scenario 4
    (13, 4, 'password123', 0),
    (14, 4, '12345678', 0),
    (15, 4, 'Password2026', 0),
    (16, 4, 'v8#Lm2!Qz9@Tp6$Rx4', 1),

    -- Scenario 5
    (17, 5, 'It makes websites load slowly.', 0),
    (18, 5, 'One breach could compromise multiple accounts.', 1),
    (19, 5, 'It prevents software updates.', 0),
    (20, 5, 'It reduces internet speed.', 0),

    -- Scenario 6
    (21, 6, 'Provide additional identity verification.', 1),
    (22, 6, 'Remove all authentication requirements.', 0),
    (23, 6, 'Make passwords publicly available.', 0),
    (24, 6, 'Allow anyone to access an account.', 0),

    -- Scenario 7
    (25, 7, 'Enter your account credentials.', 0),
    (26, 7, 'Download files from the website.', 0),
    (27, 7, 'Avoid the link and verify the official domain.', 1),
    (28, 7, 'Assume the domain is legitimate.', 0),

    -- Scenario 8
    (29, 8, 'Yes, HTTPS guarantees website safety.', 0),
    (30, 8, 'Yes, HTTPS prevents all cyberattacks.', 0),
    (31, 8, 'Yes, HTTPS verifies all website content.', 0),
    (32, 8, 'No, malicious websites can also use HTTPS.', 1),

    -- Scenario 9
    (33, 9, 'Verify the message before opening the link.', 1),
    (34, 9, 'Open the link immediately.', 0),
    (35, 9, 'Enter your personal information.', 0),
    (36, 9, 'Share the link with other users.', 0),

    -- Scenario 10
    (37, 10, 'Provide your password.', 0),
    (38, 10, 'Verify the caller through official channels.', 1),
    (39, 10, 'Provide your authentication code.', 0),
    (40, 10, 'Disable account security settings.', 0),

    -- Scenario 11
    (41, 11, 'Allow the individual to enter.', 0),
    (42, 11, 'Give the individual your access badge.', 0),
    (43, 11, 'Follow established access control procedures.', 1),
    (44, 11, 'Leave the restricted door open.', 0),

    -- Scenario 12
    (45, 12, 'Independently verify the request.', 1),
    (46, 12, 'Immediately transfer the information.', 0),
    (47, 12, 'Publish the confidential information.', 0),
    (48, 12, 'Disable organizational security controls.', 0),

    -- Scenario 13
    (49, 13, 'Download the advertised repair tool.', 0),
    (50, 13, 'Enter your payment information.', 0),
    (51, 13, 'Disable existing antivirus software.', 0),
    (52, 13, 'Close the warning and use trusted security tools.', 1),

    -- Scenario 14
    (53, 14, 'Connect the USB drive to your computer.', 0),
    (54, 14, 'Report the device according to security policy.', 1),
    (55, 14, 'Open every file on the device.', 0),
    (56, 14, 'Connect it to a coworker''s computer.', 0),

    -- Scenario 15
    (57, 15, 'Immediately pay the requested amount.', 0),
    (58, 15, 'Ignore the message and continue working.', 0),
    (59, 15, 'Isolate the device and notify security personnel.', 1),
    (60, 15, 'Connect additional storage devices.', 0);


COMMIT;