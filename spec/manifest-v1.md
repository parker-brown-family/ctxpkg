# Manifest Specification v1

**Status:** Draft
**Schema Version:** 1
**Last Updated:** 2026-05-22

---

## Overview

Every `.ctxpkg` file is a single JSON file with two top-level objects:

```json
{
  "manifest": { ... },
  "content": { ... }
}
```

The **manifest** carries identity, trust, and compatibility metadata. The **content** holds the actual context, organized into typed layers.

## File format

- Extension: `.ctxpkg` (legacy: `.lctxpkg`)
- Encoding: UTF-8 JSON
- Max size: 10 MB
- Top-level keys: `manifest`, `content`

## Manifest fields

### Required

| Field | Type | Rules |
|-------|------|-------|
| `schema_version` | `u32` | Must be `1` |
| `name` | `string` | `[a-zA-Z0-9._-]`, 1–128 chars |
| `version` | `string` | `[a-zA-Z0-9._+-]`, 1–64 chars, must not start with `.` |
| `description` | `string` | Human-readable summary |
| `created_at` | `string` | ISO 8601 datetime (UTC) |
| `layers` | `string[]` | Non-empty, no duplicates. Values: `knowledge`, `gotchas`, `graph`, `session`, `policies` |
| `integrity` | `object` | See [Integrity](#integrity) |

### Optional

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `author` | `string` | `null` | Package author or team |
| `updated_at` | `string` | `null` | ISO 8601 datetime (UTC) |
| `dependencies` | `object[]` | `[]` | Other packages required. Each: `{ name, version_req, optional? }` |
| `tags` | `string[]` | `[]` | Free-form tags for discovery |
| `provenance` | `object` | `{}` | See [Provenance](#provenance) |
| `compatibility` | `object` | `{}` | See [Compatibility](#compatibility) |
| `stats` | `object` | `{}` | See [Stats](#stats) |

## Integrity

The integrity block is **required** and **verified on every load**.

| Field | Type | Description |
|-------|------|-------------|
| `sha256` | `string` | SHA-256 of `"{name}:{version}:{content_hash}"`. 64-char lowercase hex. |
| `content_hash` | `string` | SHA-256 of `serde_json::to_string(content)` (canonical compact JSON). 64-char lowercase hex. |
| `byte_size` | `u64` | Byte length of canonical content JSON. |

### Verification algorithm

```
content_json = canonical_compact_json(content)
content_hash = sha256(content_json)
composite    = sha256("{name}:{version}:{content_hash}")
byte_size    = len(content_json)

assert manifest.integrity.content_hash == content_hash
assert manifest.integrity.sha256       == composite
assert manifest.integrity.byte_size    == byte_size
```

All three checks must pass. If any fails, the package is rejected.

## Provenance

Records where the package was created.

| Field | Type | Description |
|-------|------|-------------|
| `tool` | `string` | Tool that created the package (e.g., `"lean-ctx"`) |
| `tool_version` | `string` | Version of the tool |
| `project_hash` | `string` | Hash identifying the source project |
| `source_session_id` | `string` | Session ID that created this package |

## Compatibility

Declares what environments the package targets. Informational; not enforced on load.

| Field | Type | Description |
|-------|------|-------------|
| `min_lean_ctx_version` | `string` | Minimum runtime version |
| `target_languages` | `string[]` | e.g., `["rust", "typescript"]` |
| `target_frameworks` | `string[]` | e.g., `["axum", "react"]` |

## Stats

Package metrics. Informational.

| Field | Type | Description |
|-------|------|-------------|
| `total_entries` | `u32` | Total number of content entries across all layers |
| `compression_ratio` | `f64` | Ratio of compressed to uncompressed size |

## Content layers

The `content` object contains one key per declared layer. Only layers listed in `manifest.layers` should be present.

### `knowledge`

```json
{
  "facts": [...],
  "patterns": [...],
  "insights": [...],
  "exported_at": "2026-05-20T10:00:00Z"
}
```

- **facts**: Domain facts, decisions, best practices. Each has `category`, `key`, `value`, `confidence`.
- **patterns**: Code patterns, naming conventions, architectural patterns.
- **insights**: Higher-level observations derived from facts and patterns.

### `gotchas`

```json
{
  "gotchas": [...],
  "exported_at": "2026-05-20T10:00:00Z"
}
```

Each gotcha: `{ id, category, severity, trigger, resolution, file_patterns[], confidence }`

### `graph`

```json
{
  "nodes": [...],
  "edges": [...],
  "exported_at": "2026-05-20T10:00:00Z"
}
```

- **nodes**: `{ kind, name, file_path, line_start?, line_end?, metadata? }`
- **edges**: `{ source_path, source_name, target_path, target_name, kind, metadata? }`

### `session`

```json
{
  "task_description": "...",
  "findings": [...],
  "decisions": [...],
  "next_steps": [...],
  "files_touched": [...],
  "exported_at": "2026-05-20T10:00:00Z"
}
```

When imported, session findings and decisions merge into the knowledge layer as facts.

### `policies`

```json
{
  "rules": [...],
  "constraints": [...],
  "gates": [...],
  "exported_at": "2026-05-20T10:00:00Z"
}
```

Security rules, compliance constraints, and quality gates that agents must respect.

## Transport

For cross-machine sharing, packages can be wrapped in a `TransportEnvelopeV1`:

```json
{
  "version": 1,
  "header": { "timestamp": "...", "sender": "..." },
  "payload": { ... },
  "signature": {
    "method": "hmac-sha256",
    "value": "..."
  }
}
```

HMAC-SHA256 is computed over `header + payload`. The receiving side must verify the signature before importing.

Max envelope size: 2 MB.

## Extension points

Implementations may add custom layer types beyond the five defined here. Custom layers should use a namespaced key (e.g., `x-myorg-metrics`) and be ignored by implementations that don't recognize them.

## Versioning

This specification uses `schema_version` for forward compatibility. Implementations should:

1. Reject packages with unknown `schema_version`
2. Accept packages with known `schema_version` even if optional fields are missing
3. Preserve unknown fields when round-tripping packages
