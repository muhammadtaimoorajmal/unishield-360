# Database

UniShield 360 stores its data in a relational database through SQLAlchemy 2. SQLite is the default for development; PostgreSQL 17 is used in production (the Compose stack) and every migration is tested on both in CI.

The schema is versioned with **Alembic**. Every change to the models comes with a migration, and the application refuses to report itself ready while the database schema is out of date.

## Entity-relationship diagram

```mermaid
erDiagram
    users ||--o{ enrollments : "enrolls in"
    courses ||--o{ enrollments : has
    courses ||--o{ class_sessions : schedules
    users |o--o{ class_sessions : teaches
    class_sessions ||--o{ attendance_records : has
    users ||--o{ attendance_records : "attends"
    users ||--o{ refresh_tokens : "signs in with"
    users |o--o{ audit_events : "acts / is affected"
    users |o--o{ violations : reviews
    cameras ||..o{ violations : "raises (by key)"
    users |o--o| site_policies : "last changed"

    users {
        int id PK
        string name "NOT NULL"
        enum role "student | faculty | security | admin | owner"
        enum gender "male | female | NULL"
        string email UK "needed to sign in"
        string password_hash "Argon2id, NULL = cannot sign in"
        bool is_active
        datetime last_login_at "UTC"
        enum locale "en | ur (interface language)"
        string student_roll_no UK
        string department
        string semester
        string section
        string face_encoding "reserved (Modules 18-20)"
        datetime created_at "UTC"
    }
    courses {
        int id PK
        string course_code UK
        string name
        enum type "theory | lab | combined"
        enum gender_allocation "male | female | mixed"
        int credit_and_weekly_hours "five columns, all >= 0"
        int semester_weeks "1..52"
        string semester_name
        date start_date
        string instructor "display name"
        json theory_schedule
        json lab_schedule
    }
    enrollments {
        int id PK
        int student_id FK
        int course_id FK
        enum enrollment_type "theory | lab | both"
        datetime enrolled_at "UTC"
    }
    class_sessions {
        int id PK
        int course_id FK
        int instructor_id FK "faculty/admin or NULL"
        enum session_type "theory | lab"
        enum status "pending | completed"
        date date
        time start_time
        time end_time
        datetime created_at "UTC"
    }
    attendance_records {
        int id PK
        int session_id FK
        int student_id FK
        enum status "present | absent | leave | unmarked"
        float absences_count ">= 0"
    }
    violations {
        int id PK
        datetime timestamp "UTC"
        enum type "uniform | proximity"
        string camera_id "camera key"
        string snapshot_path
        float confidence_score "0..1 or NULL"
        enum status "pending | confirmed | dismissed"
        string details "English sentence"
        json facts "rule, distance, people, close-ups"
        string clip_path "short video, or NULL"
        int occurrences ">= 1, repeats merged"
        datetime last_seen_at "UTC or NULL"
        datetime evidence_deleted_at "retention, UTC or NULL"
        int reviewed_by_id FK "SET NULL"
        datetime reviewed_at "UTC"
    }
    refresh_tokens {
        int id PK
        int user_id FK "CASCADE"
        string token_hash UK "SHA-256, never the token"
        string family_id "one per sign-in"
        datetime expires_at "UTC"
        datetime revoked_at "UTC or NULL"
        string user_agent
        string ip_address
    }
    cameras {
        int id PK
        string key UK "stored on events"
        string name
        string location
        string source "may hold a stream password"
        bool enabled
        bool mirror
        float hfov_deg "10..170"
        bool mixing_enabled
        bool uniform_enabled
        float mixing_distance_m "0.5..50"
        float distance_scale "0.25..4"
        json zones "watch and ignore polygons"
        datetime created_at "UTC"
        datetime updated_at "UTC"
    }
    site_policies {
        int id PK "always 1"
        bool uniform_enabled
        string uniform_top "the uniform in words"
        json uniform_bottoms "allowed trousers"
        float uniform_threshold "-0.2..0.2"
        bool mixing_enabled
        float mixing_min_seconds "0..60"
        bool clips_enabled
        int merge_minutes "0..60"
        int retention_days "1..3650"
        int dismissed_retention_days "0..3650"
        datetime updated_at "UTC"
        int updated_by_id FK "SET NULL"
        string updated_by_name "kept after deletion"
    }
    audit_events {
        int id PK
        datetime created_at "UTC, indexed"
        enum action "signed_in | role_changed | ..."
        int actor_id FK "SET NULL"
        int target_id FK "SET NULL"
        string actor_name "kept after deletion"
        string target_name "kept after deletion"
        json details "changed fields, never secrets"
        string ip_address
    }
```

`violations.camera_id` holds the camera's key rather than a foreign key, so an event keeps naming its camera after the camera is renamed or removed. `violations` is not linked to people yet. Events are flags for human review and do not identify anyone (see the [roadmap](roadmap.md), Modules 18–22).

## Integrity rules enforced by the database

| Rule | How |
| --- | --- |
| Enum columns accept only known values | Named `CHECK` constraints (`ck_<table>_<column>`). Values are stored in lower case |
| Required values are present | `NOT NULL` on names, codes, types, statuses, dates and timestamps |
| A student is enrolled in a course at most once | `UNIQUE (student_id, course_id)` |
| A student has at most one attendance record per session | `UNIQUE (session_id, student_id)` |
| Hours are non-negative; a semester is 1–52 weeks; absences ≥ 0; confidence in [0, 1]; an event happened at least once | `CHECK` constraints |
| No orphaned rows | Foreign keys with `ON DELETE CASCADE`. Deleting a course removes its enrollments, sessions and attendance; deleting a user removes their enrollments and attendance |
| Deleting an instructor keeps their sessions | `class_sessions.instructor_id` uses `ON DELETE SET NULL` |
| There is one set of detection rules | `site_policies` accepts only the row with `id = 1`; threshold, minimum time, merge window and retention periods are range-checked |
| The access history outlives the accounts it mentions | `audit_events.actor_id` and `target_id` use `ON DELETE SET NULL`; the names are copied into the event |

SQLite ignores foreign keys unless asked, so every connection enables `PRAGMA foreign_keys=ON`. File databases also use write-ahead logging (`journal_mode=WAL`) and a 5-second busy timeout, so the API and the video-pipeline thread can read and write at the same time.

### Timestamps

All timestamps are stored as UTC (naive `TIMESTAMP` columns, one convention on every backend) through the `UTCDateTime` column type. The API always returns them as timezone-aware ISO-8601 strings ending in `Z`, for example `2026-06-17T18:26:40.523672Z`, so clients can convert them to local time without guessing.

### Constraint naming

`Base.metadata` uses a naming convention, so every index and constraint has a predictable name (`ix_`, `uq_`, `ck_`, `fk_`, `pk_` + table + columns). Migrations rely on these names to alter constraints, which is essential on SQLite, where tables are rebuilt to change them.

## Migrations

| Revision | Purpose |
| --- | --- |
| `0001` legacy baseline | The prototype schema, exactly as the prototype created it. Never edit this revision |
| `0002` schema constraints | Cleans legacy data, then adds the constraints, indexes and foreign-key rules above. Renames `users.enrollment_date` to `created_at` |
| `0003` authentication | Sign-in fields on `users`, the `security` role, the `refresh_tokens` table, reviewer and review time on `violations`; evidence paths become relative to the media folder |
| `0004` owner and audit | The `owner` role and the `audit_events` table. Downgrading turns owners into administrators |
| `0005` user language | `users.locale` (`en` or `ur`, default `en`): the interface language each account uses on every device |
| `0006` cameras | The `cameras` table (the camera registry) and the camera audit actions |
| `0007` site calibration | Per-camera rules, mixing distance, distance correction and zones on `cameras` (existing cameras get the defaults), and `violations.facts` |
| `0008` site policy | The `site_policies` table (the detection rules edited in the web app, filled from the settings on first start) and the `policy_updated` audit action |
| `0009` evidence | Event clips, merged repeats (`occurrences`, `last_seen_at`) and retention (`evidence_deleted_at`) on `violations`; the evidence settings on `site_policies` (existing installations get clips on, a 5-minute merge window, 90 days and 7 days for dismissed events) |

### Applying migrations

The server applies pending migrations on startup (`UNISHIELD_DATABASE_AUTO_MIGRATE=true`, the default). To run them as a separate step, which is recommended in production, use:

```bash
cd backend
python -m app.db status     # current and latest revision
python -m app.db upgrade    # apply pending migrations
```

When `UNISHIELD_DATABASE_AUTO_MIGRATE=false` and the schema is behind, `GET /health/ready` returns **503** with `"schema <current>, expected <head>: run migrations"`.

### Upgrading a prototype database

Databases created by the prototype have tables but no `alembic_version` table. `python -m app.db upgrade` (and the startup migration) detects this automatically:

1. The SQLite file is copied first, next to the original: `unishield.db.bak-<UTC timestamp>`.
2. The database is stamped at revision `0001`, because its tables already match the baseline.
3. Revision `0002` cleans the data and adds the constraints. Each clean-up step that changes anything is logged with a row count.

The clean-up in `0002` is **irreversible** (the backup is not):

| Problem | Action |
| --- | --- |
| Enum values in mixed case or with spaces | Trimmed and lower-cased |
| Unknown enum values | Replaced with the column default (`role → student`, `status → pending/unmarked`, …); an unknown `gender` becomes NULL |
| Sessions with an unknown type or no date/time, or whose course no longer exists | Deleted together with their attendance |
| Violations of an unknown type | Deleted |
| Attendance records pointing at deleted sessions or users | Deleted |
| Duplicate enrollments or attendance records | The oldest row is kept |
| `class_sessions.instructor_id` pointing at a student (the prototype hard-coded user 1) | Cleared |
| Missing names, course codes, hours, schedules or timestamps | Back-filled with a placeholder or default |
| Confidence scores outside [0, 1] | Cleared |

Upgrading the development database of the original prototype removed **80 orphaned attendance records** (pointing at sessions 151–230, which no longer existed) and cleared **32 session instructor references** that pointed at a student.

### Writing a new migration

1. Change the models in `backend/app/models/`.
2. Generate a revision and **review it by hand**. Autogenerate does not detect CHECK constraints or data changes:

   ```bash
   cd backend
   alembic revision --autogenerate -m "add something"
   ```

3. Name constraints explicitly, wrapped in `op.f("ck_table_name")`. Keep migrations self-contained: do not import application code, which will change after the migration is written.
4. Prove the models and the migrations agree:

   ```bash
   alembic upgrade head && alembic check     # "No new upgrade operations detected."
   pytest tests/test_database.py
   ```

SQLite cannot alter most constraints in place, so `env.py` enables Alembic *batch mode* for SQLite: the table is copied into a new table with the new definition. During migrations, foreign-key enforcement is switched off so that dropping the old table cannot cascade into child tables. Integrity is then verified with `PRAGMA foreign_key_check` before the migration commits, and a migration that introduces a violation is rolled back. DDL on SQLite runs inside a real transaction, so a failed migration leaves the database unchanged.

## Demo data

Never use real student data for demonstrations. The project ships a synthetic data set:

```bash
cd backend
python -m app.db seed                  # into an EMPTY database
python -m app.db seed --students 60    # more students
python -m app.db seed --reset          # back up, wipe and re-seed (development only)
```

The seed creates an administrator, three faculty members, 40 students with `DEMO-` roll numbers, and three courses (combined, theory-only and lab-only) in a 16-week semester that is half-way through. Every session before today is marked, with attendance that includes eligible, at-risk and not-eligible students. The data is fictional and deterministic for a given date and `--seed`.

To keep demo data apart from a real database, point the commands and the server at a separate file:

```bash
python -m app.db --database-url sqlite:///demo.db seed
UNISHIELD_DATABASE_URL=sqlite:///demo.db uvicorn app.main:app --reload
```

## PostgreSQL

Install the driver with `pip install -e ".[postgres]"` and set, for example:

```bash
UNISHIELD_DATABASE_URL=postgresql+psycopg://unishield:secret@localhost:5432/unishield
```

The models use portable types (non-native enums with CHECK constraints, naive UTC timestamps, JSON), and the clean-up SQL avoids SQLite-only syntax. PostgreSQL is not yet verified by automated tests; that starts in Module 5, with a PostgreSQL service in CI and in the Docker Compose stack.
