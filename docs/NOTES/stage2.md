# Stage 2 notes: accounts

## gateway/config.py
- The dials for accounts: password length 10-256, the username pattern, reserved names, a short list of blocked word fragments, 70 common passwords, 30-minute reset links.
- Kept in one file so a rule can change without touching the logic; tests read the same values.
- Code owns these rules: the page may show a tick, but the server checks again.

## gateway/db.py
- The tables: users (with role, token_version and a public Game ID like TQ-AB23CD45), reset_tokens and refresh_tokens.
- Two unique indexes on lower(email) and lower(username) make the database itself refuse a duplicate in any capitals, even if two sign-ups arrive at the same moment.
- Every token table points to users with ON DELETE CASCADE, and SQLite turns foreign keys on, so deleting an account removes its tokens.
- `bump_token_version` adds 1 to the player's version and revokes their refresh tokens: this is how a reset signs out every session (Prompt 3 checks the version on every call).

## gateway/accounts.py
- All account rules, in plain Python: email cleaned and lowercased by a library, username checked, password checked, both boxes compared, then hashed with Argon2 (random salt per password).
- Sign-in always runs one Argon2 verify, against a dummy hash when the email is unknown, and always gives "Email or password is wrong." so a stranger cannot tell which accounts exist.
- Forgot password always gives the same reply; only the SHA-256 hash of the reset token is stored, and the link puts the token after `#` so it never reaches a server log.
- Reset, change password, change username and delete each need proof (the token or the current password). Code owns: who is who, whether a password is good enough, whether a token is still valid.

## gateway/mailer.py
- Sends plain-text mail through SMTP (Mailpit on 127.0.0.1:1025 while developing).
- Logs only the subject and the error type, never the body, because the body holds the reset link.

## gateway/main.py
- The HTTP routes for the account functions, using the shared error shape `{message, code}`; validation errors never repeat what was typed.
- Login returns only the username and Game ID. `after_login` is the empty hook where Prompt 3 sets the JWT cookie and the rate limit.
- Every response carries `Cache-Control: no-store` because these answers are personal.
