# Security Policy & Design Controls

## Built-In Security Controls

- **Password Storage:** Passwords are hashed using Argon2 (`pwdlib.PasswordHash.recommended()`).
- **Stateless Access + Rotating Refresh Tokens:** Access tokens are short-lived HS256 JWTs (`30m` default). Refresh tokens are high-entropy random tokens stored as **SHA-256 digests** in PostgreSQL (`refresh_tokens`), rotated on every `/refresh` call, and revoked across all user sessions if token reuse is detected.
- **Multi-Tenant Isolation (Anti-IDOR):** All expense, budget, and recurring queries filter by both resource `id` and `current_user.id` at the SQL level, returning `404 Not Found` to avoid resource enumeration.
- **Brute-Force Protection:** `/register`, `/login`, `/demo-login`, and `/refresh` are protected by a thread-safe sliding-window rate limiter returning `429 Too Many Requests` with `Retry-After`.
- **CSV Safety:** Exports neutralize spreadsheet formula injection (`=`, `+`, `-`, `@`, `\t`, `\r`) by prefixing `'`; imports enforce `2 MB` / `1,000`-row caps and validate every row atomically before commit.
- **XSS Mitigation:** All dynamic UI rendering in `frontend/script.js` uses `textContent` and `document.createElement` rather than `innerHTML`.

## Reporting a Vulnerability

If you discover a security issue, please avoid opening a public issue with exploit details. Instead, open a private security advisory on GitHub or contact the maintainer directly via [GitHub](https://github.com/ritesh44444).
