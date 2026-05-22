# Example: security-review

A context package containing OWASP-aligned security review patterns, common vulnerability gotchas, and code review checklists.

## Layers

- `knowledge` — Security review best practices, OWASP Top 10 patterns, secure coding guidelines
- `gotchas` — Common security pitfalls (SQL injection, XSS, CSRF, auth bypass)
- `graph` — Relationships between security controls and code patterns

## Usage

```bash
lean-ctx pack import security-review-1.2.0.ctxpkg --apply
```

Or install from a registry:

```bash
lean-ctx pack install verified/security-review
```

## Use case

An AI agent reviewing a pull request loads this package to understand security best practices, known vulnerability patterns, and the resolution steps for common issues. Instead of relying on general training data, the agent works with curated, versioned, and verified security knowledge.
