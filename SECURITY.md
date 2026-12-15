# Security Policy

UniShield 360 processes camera footage and personal academic records, and will later process biometric data. Security and privacy reports are taken seriously.

## Supported versions

The project is in an active pre-1.0 rebuild. Only the latest release on `main` receives fixes.

| Version | Supported |
| --- | --- |
| Latest `0.x` release | ✅ |
| Older releases | ❌ |

## Reporting a vulnerability

**Please do not open a public issue for security problems.**

Report vulnerabilities privately through GitHub:

1. Go to the repository's **Security** tab.
2. Click **Report a vulnerability** to open a private advisory.

Please include:

- a description of the issue and its impact;
- steps to reproduce, or a proof of concept;
- the affected version or commit;
- any suggested fix.

You can expect an acknowledgement within **5 working days**. After investigation, a fix and coordinated disclosure will be agreed with you. Reporters are credited unless they prefer otherwise.

## Scope

The following are especially relevant:

- authentication or authorisation bypass;
- exposure of personal data, camera streams, evidence snapshots or biometric templates;
- injection, path-traversal or remote-code-execution flaws;
- weaknesses in how model weights are downloaded or verified.

## Known limitations of the prototype

Since v0.4.0 every endpoint except the health checks requires sign-in and a suitable role; the design is documented in [docs/authentication.md](docs/authentication.md). UniShield 360 is still pre-1.0: before handling real personal data, follow the production checklist in that document (HTTPS, a strong `UNISHIELD_SECRET_KEY`, no demo accounts) and wait for the hardening and governance modules (27 and 29) for a full deployment. Known issues are tracked in the [project audit](docs/project-audit.md).
