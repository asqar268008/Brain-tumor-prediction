# Security Policy

## Supported Versions

Only the latest release on the `main` branch receives security updates.

| Version | Supported |
| ------- | --------- |
| 3.0.x   | Yes       |
| < 3.0   | No        |

## Reporting a Vulnerability

If you discover a security vulnerability in NeuroScan AI, please do **not** open a public GitHub issue with exploit details.

Instead, report it privately via GitHub Security Advisories or email the maintainer listed in `pyproject.toml`. Include:
- A concise description of the issue and potential impact.
- Steps to reproduce or a proof of concept.
- Any affected endpoint, file path, or configuration setting.

You can expect an initial acknowledgment within 3 business days and a status update once the report has been triaged.

## Deployment Security Checklist

- Serve the application strictly over HTTPS with `SESSION_COOKIE_SECURE=true`.
- Enable `TRUST_PROXY_HEADERS=true` **only** when running behind a trusted reverse proxy that overwrites `X-Forwarded-For`, `X-Forwarded-Proto`, and `X-Forwarded-Host`.
- Configure database and SMTP credentials via secrets or environment variables, never in source control.
- For multi-worker deployments, enforce rate limiting at the reverse proxy or with a shared store (in addition to the built-in in-memory limiter).
