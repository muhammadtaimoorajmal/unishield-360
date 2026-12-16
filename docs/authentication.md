# Authentication and access control

UniShield 360 handles CCTV evidence, attendance records and, later, biometric data. Every API endpoint except the health checks requires a signed-in user, and every user can do only what their role allows. This document explains how sign-in works, what each role may do, and how to operate it in production.

## Roles

| Role | Who | Can do |
| --- | --- | --- |
| `owner` | The platform owner (the product's licensor, or the person a customer appoints) | Everything an administrator can, plus creating, changing and deactivating administrator and owner accounts |
| `admin` | IT office, registrar | Everything else: manage faculty, security and student accounts and the course catalogue, all attendance work, cameras and policy events |
| `faculty` | Instructors | Rosters, enrollment, class sessions, attendance marking, students' eligibility |
| `security` | Campus security and discipline staff | Live cameras, evidence images, reviewing uniform and gender-mixing events |
| `student` | Students | Their own attendance and eligibility |

Monitoring (cameras and policy events) and academic work (attendance) are deliberately separate: faculty do not see CCTV evidence, and security staff do not see attendance.

### Who can manage whom

Access to the platform is controlled by its owner. The rules are enforced by the API (`app/services/access.py`); the web app only reflects them.

| Signed in as | Can create or change | Can give the roles |
| --- | --- | --- |
| `owner` | Every account | Student, faculty, security officer, administrator, owner |
| `admin` | Faculty, security officers and students | Student, faculty, security officer |

- An administrator who tries to change an owner or administrator account receives `403`, as does one who tries to give the administrator or owner role.
- Nobody can change their own role or deactivate their own account (`409`), so the last owner cannot lock themselves out by mistake. Everyone can still edit the other details of their own account.
- Changing a role, deactivating an account or resetting a password signs that user out on every device at once.

### Endpoint permissions

The owner has every permission an administrator has; the `admin` column applies to both.

| Endpoints | admin | faculty | security | student |
| --- | :-: | :-: | :-: | :-: |
| `GET /`, `/health/*` (public) | ✅ | ✅ | ✅ | ✅ |
| `/api/v1/auth/*` (own session, password, devices and activity) | ✅ | ✅ | ✅ | ✅ |
| `PATCH /api/v1/auth/me` (own display name) | ✅ | ✅ | ✅ | — |
| `PATCH /api/v1/auth/me` (own interface language) | ✅ | ✅ | ✅ | ✅ |
| `GET /api/v1/attendance_module/courses` | ✅ | ✅ | ✅ | ✅ |
| Course create, update, delete | ✅ | — | — | — |
| `/api/v1/users` (user administration, limited by the table above) | ✅ | — | — | — |
| `GET /api/v1/audit` (access log) | ✅ | — | — | — |
| Rosters, enrollment, sessions, marking, `attendance_module/users` | ✅ | ✅ | — | — |
| `GET …/students/{id}/summary`, `GET /api/v1/attendance/{id}` | ✅ | ✅ | — | own record only |
| `/api/v1/violations`, review | ✅ | — | ✅ | — |
| `GET /api/v1/cameras`, camera streams, status and snapshots, `/api/v1/video_feed`, `/api/v1/media/*`, `WS /ws/live-alerts` | ✅ | — | ✅ | — |
| Camera add, edit, remove | ✅ | — | — | — |
| `GET /api/v1/policy` (detection rules) | ✅ | — | ✅ | — |
| Detection rules change, uniform preview | ✅ | — | — | — |

Unauthenticated requests receive `401`; signed-in users without permission receive `403`. The rules are enforced by the API (`app/api/deps.py`). The web app hides pages a role cannot use, but it is not the security boundary.

## How sign-in works

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as API
    participant D as Database
    B->>A: POST /api/v1/auth/login {email, password}
    A->>D: verify Argon2id hash, store SHA-256 of a new refresh token
    A-->>B: access token (JSON) + cookies: access (HttpOnly), refresh (HttpOnly), csrf (readable)
    B->>A: API calls with cookies (+ X-CSRF-Token on writes)
    Note over B,A: 15 minutes later the access token expires
    B->>A: POST /api/v1/auth/refresh (refresh cookie)
    A->>D: revoke the old refresh token, store the new one (same family)
    A-->>B: new access, refresh and csrf cookies
```

- **Passwords** are hashed with **Argon2id**. Hashes made with older parameters are upgraded at the next sign-in. Passwords must be 10–128 characters, use at least four different characters, and must not contain the user's name or the local part of their email.
- **Access tokens** are signed JWTs (HS256) valid for 15 minutes (`UNISHIELD_ACCESS_TOKEN_MINUTES`). They contain only the user ID; the user is loaded from the database on every request, so deactivating an account or changing a role takes effect immediately.
- **Refresh tokens** are random 256-bit values valid for 7 days (`UNISHIELD_REFRESH_TOKEN_DAYS`). Only their SHA-256 hash is stored. Each refresh **rotates** the token. If a token that was already used is presented again, the entire session family is revoked: whoever stole the token and the real user are both signed out.
- **Sign-out** revokes the refresh token. **Changing a password**, an administrator **resetting** it, or **deactivating** an account revokes every session of that user.

### Browser sessions and CSRF

The web app never stores tokens in JavaScript-readable storage. Tokens live in cookies:

| Cookie | Flags | Purpose |
| --- | --- | --- |
| `unishield_access` | HttpOnly, SameSite=Lax, path `/` | Access token; also lets `<img>` and `<video>` tags load evidence images, clips and the MJPEG stream |
| `unishield_refresh` | HttpOnly, SameSite=Strict, path `/api/v1/auth` | Refresh token, sent only to the auth endpoints |
| `unishield_csrf` | readable, SameSite=Lax | CSRF token the web app echoes in `X-CSRF-Token` |

Cookies are marked `Secure` in production (`UNISHIELD_COOKIE_SECURE`, default on when `UNISHIELD_ENVIRONMENT=production`).

Requests authenticated by cookie that change state (`POST`, `PUT`, `PATCH`, `DELETE`) must carry the CSRF header (double-submit pattern). API clients may instead send `Authorization: Bearer <access token>`; bearer requests need no CSRF header because browsers never add them automatically.

The live-alerts WebSocket accepts a bearer header or the access cookie. A cookie is accepted only when the handshake's `Origin` is one of `UNISHIELD_CORS_ORIGINS`, which prevents cross-site WebSocket hijacking. Rejected sockets are closed with code `4401`.

### Signed-in devices

Every sign-in starts a session family: the chain of refresh tokens that rotation produces for one browser. `GET /api/v1/auth/sessions` lists the caller's live families with the browser (user agent), IP address, sign-in time and last activity, and marks the one making the request. Users can sign out a single other device (`DELETE /api/v1/auth/sessions/{id}`) or every device except the current one (`POST /api/v1/auth/sessions/revoke-others`). The current session is ended with the normal sign-out instead, so the endpoint returns `409` for it. A session of another user is reported as not found.

### Audit trail

Every security-relevant action is written to the `audit_events` table in the same transaction as the change itself:

| Action | Recorded when |
| --- | --- |
| `signed_in`, `signed_out` | A user signs in or out |
| `password_changed` | A user changes their own password |
| `session_revoked` | A user signs out one or more of their other devices |
| `profile_updated` | A user changes their own display name |
| `user_created`, `user_updated` | An administrator or owner creates or edits an account (the changed fields, old and new values) |
| `role_changed` | A role is granted or withdrawn, including from the command line |
| `user_deactivated`, `user_reactivated` | An account is switched off or on |
| `password_reset` | An administrator or owner sets a new password for someone |
| `camera_created`, `camera_updated`, `camera_deleted` | An administrator or owner adds, edits or removes a camera (changed settings; stream passwords masked, zones as a count) |
| `policy_updated` | An administrator or owner changes the detection rules (each changed rule, before and after) |

Each event stores who acted, whose account was affected, both names as they were at the time (so the history survives later renames and deletions), the IP address and the time. Passwords and password hashes are never written to the trail. Owners and administrators read it with `GET /api/v1/audit` (filters: `action`, `user_id`; paged newest first) and on the **Access log** tab of *Users & access*. Every user sees the events on their own account under *My account → Recent activity* (`GET /api/v1/auth/activity`).

### Brute-force protection

After `UNISHIELD_LOGIN_MAX_ATTEMPTS` (5) failed sign-ins within `UNISHIELD_LOGIN_WINDOW_SECONDS` (15 minutes), further attempts for that account, or from that IP address, receive `429 Too Many Requests` with a `Retry-After` header. A successful sign-in clears the account counter. Failed and successful sign-ins are logged.

The limiter is held in memory per API process. Deployments with several API processes get a shared limiter with Redis in Module 16.

### Other protections

- Evidence images are no longer a public static folder. They are served by `GET /api/v1/media/{path}` to admins and security officers only, with path-traversal protection, a file-type allowlist (images and WebM clips, each sent with its own content type and `X-Content-Type-Options: nosniff`) and `Cache-Control: private`.
- Every response carries `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin` and a `Permissions-Policy` that disables camera, microphone and geolocation access for the API origin.
- Unknown emails and wrong passwords produce the same response and take the same time, so sign-in cannot be used to discover accounts.

## Operating it

### First owner and administrators

```bash
cd backend
python -m app.db create-owner --email owner@example.com --name "Platform Owner"
python -m app.db create-admin --email it-office@university.edu --name "IT Office"     # optional
```

Inside Docker, prefix the commands with `docker compose exec backend`. Each command prompts for the password twice (or reads it from standard input with `--password-stdin`, for scripts). Running it for an existing email turns that account into an active owner or administrator with the new password and signs out its sessions. This is also the recovery procedure for a locked-out owner, and it is recorded in the audit trail with the source "command line".

The owner then grants administrator access in the web app (*Users & access*), and administrators create the other accounts there or with `POST /api/v1/users`. Users without a password, such as imported students, exist for attendance but cannot sign in.

### Demo accounts

`python -m app.db seed` creates five demo accounts that share the password `UniShield-Demo-2026`:

| Role | Email |
| --- | --- |
| owner | `owner@example.edu` |
| admin | `admin@example.edu` |
| faculty | `faculty@example.edu` |
| security | `security@example.edu` |
| student | `student@example.edu` |

They exist for demonstrations only. Never seed a production database, or pass `--no-accounts` if you must.

### Production checklist

1. Set `UNISHIELD_ENVIRONMENT=production`.
2. Set `UNISHIELD_SECRET_KEY` to a random value of at least 32 characters. The server refuses to start in production without one. Generate it with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Changing the key signs everybody out.
3. Serve the API and the web app over HTTPS, preferably from the same site (for example `https://unishield.university.edu` and `https://unishield.university.edu/api`, or `api.` and `app.` subdomains of the same domain), so the SameSite cookies work.
4. Set `UNISHIELD_CORS_ORIGINS` to the exact web-app origin and, for the web app, `NEXT_PUBLIC_API_URL` to the API base URL.
5. Create the platform owner with `create-owner` (and administrators in the web app or with `create-admin`); do not seed demo data.

Outside production, an unset secret key is replaced by a random key at startup, with a warning. Everyone is then signed out whenever the server restarts.
