# RFC 0001: A portable, reproducible `content_hash`

**Status:** Draft
**Author:** <github-handle>
**Date:** (draft)

## Summary

`content_hash` is defined as `SHA-256 of serde_json::to_string(content)`. `serde_json::to_string` is
not a language-neutral canonical form, so an independent (non-`serde_json`) producer cannot reliably
reproduce the hash, and packages it creates fail the on-load integrity check. This RFC documents the
problem with a runnable, cross-language proof; shows that the deeper question is *what `content_hash`
is for* (tamper-detection vs. cross-producer identity); and proposes a concrete, language-neutral
definition — JCS (RFC 8785) plus four normalization rules and a conformance test-vector suite —
while recording the alternatives and their trade-offs.

A reproducible proof accompanies this RFC under `tools/canonical-json-proof/` (`./prove.sh`).

## Motivation

The format's headline property is "verifiable by **any** agent," with integrity "verified on every
load." That promise holds only if independent implementations compute the *same* `content_hash` for
the same `content`. They do not.

`serde_json::to_string` is the behavior of one library, undocumented as a canonical form. Three
independent, good-faith implementations (Rust `serde_json`, Python `json`, Node `JSON.stringify`)
produce **three different byte strings — and three different SHA-256 values — for the same `content`**
(`tools/canonical-json-proof/PROOF_RESULTS.txt`). The divergences:

- **Key ordering** — `serde_json` `Value` sorts (BTreeMap); `JSON.stringify` / `json.dumps` preserve
  insertion order. (And `serde_json`'s order depends on the `preserve_order` build feature.)
- **Integer-valued floats** — `1.0` serializes as `1.0` (Rust/Python) or `1` (JS).
- **Non-ASCII** — `json.dumps` defaults to `\uXXXX`; the others emit raw UTF-8.

Consequence: a producer written in anything other than Rust-with-`serde_json` generally cannot emit a
package that verifies. In particular `JSON.stringify` — the most common JSON encoder in agent tooling
— *structurally cannot* match, because it collapses `1.0 → 1` with no opt-out.

The current example package masks this: its `integrity` block is the placeholder string
`"example-hash-not-for-production"` with `byte_size: 2048` against a 4303-byte file, so it does not
self-verify under the spec's own algorithm.

## Specification

### 0. State the purpose

Add a sentence to the spec declaring what `content_hash` is **for**. The recommendation below assumes
the goal is **cross-producer identity** (the same `content` from any producer yields the same hash),
which is what "verifiable by any agent" implies and what a registry/dedup direction needs. If instead
the goal is only **tamper-detection of a specific artifact**, see Alternatives (byte-preservation).

### 1. Canonicalization: JCS (RFC 8785)

Define `content_hash = SHA-256( JCS(content) )`, where `JCS` is the JSON Canonicalization Scheme
(RFC 8785): object keys sorted by UTF-16 code units, ECMAScript number formatting, minimal string
escaping, UTF-8, no insignificant whitespace. `serde_json` is named only as *one conforming
mechanism*; conformance is defined by RFC 8785, not by any library.

Proof that this converges: the same three implementations, re-run under JCS, produce **byte-identical
output and identical SHA-256** — including Node, which was previously locked out
(`PROOF_RESULTS.txt`, "PROPOSED FIX" section).

### 2. Four normalization rules JCS does not cover

JCS standardizes serialization, not the *data* fed to it. The following are required for portability
(each proven in `tools/canonical-json-proof/EDGE_CASES.md` / `EDGE_RESULTS.txt`):

1. **Integer range.** Numbers in hashed `content` MUST be within IEEE-754 double-exact range
   (±(2⁵³−1)). Proof: `9007199254740993` round-trips as `…992` through a JS `Number`.
2. **Unicode normalization.** All string content MUST be normalized to NFC before hashing. Proof:
   `café` as NFC vs. NFD yields different hashes.
3. **Well-formed Unicode.** Lone surrogates MUST be rejected at load (not crash). Proof: `"\ud800"`
   crashes Python and Rust producers and is silently accepted by Node.
4. **Content shape.** Define one rule for optional/empty fields before hashing — RECOMMENDED: omit
   `null` and empty (`[]`, `{}`) optional fields. Proof: `{"a":1,"b":null}`, `{"a":1,"b":[]}`, and
   `{"a":1}` are three different hashes, so producers that fill defaults and producers that omit them
   disagree.

### 3. Conformance test vectors

Ship a `tests/` vector set (input `content` → expected canonical bytes → expected `content_hash`),
emphasizing number formatting (exponentials, large/small magnitudes). Number→string is the hardest
part of JCS and naive hand-rolled implementations diverge on it (`EDGE_CASES.md`, "Class C"). Test
vectors let any implementation prove conformance; an exporter SHOULD bind a vetted JCS library rather
than hand-roll.

### 4. Note the type collision

`1.0` and `1` hash identically under JCS. Document that the format does not distinguish an integer
from an integer-valued float in hashed content.

## Backward compatibility

This changes the bytes hashed, so `content_hash` / `sha256` values change for any `content`
containing integer-valued floats or non-ASCII (and, per §2, packages relying on `null`/empty optional
fields). **Migration cost today is effectively zero:** there are no real packages to migrate — the
sole example carries a placeholder hash. Adopting a portable definition now, under `schema_version: 1`,
is far cheaper than after an ecosystem of producers exists. The `exported_at`-inside-`content`
question (identical knowledge exported at two times hashes differently) is orthogonal and can be
handled separately (exclude generated timestamps from hashed content, or accept it).

## Alternatives

- **Byte-preservation (hash the literal `content` bytes; no canonicalization).** Trivially portable
  (proven: 26/26 edge fixtures converge, 0 crashes) and the natural fit if the goal is tamper-detection
  only. But in a single readable `{manifest, content}` file the verifier cannot recover `content`'s
  bytes from a stock parser; it requires either a standardized byte-span scanner or storing `content`
  as an opaque payload (losing inline readability). See `tools/canonical-json-proof/ALTERNATIVES.md`
  and `isolation/`.
- **Deterministic CBOR / dag-cbor.** Binary; removes escaping/whitespace ambiguity and keeps integers
  exact on the wire. Strong if the format wants to be a content-addressed substrate, but fights the
  "single readable JSON file" property; not recommended to lead with.
- **TUF-style "Canonical JSON" (integers only, floats forbidden).** Sidesteps number-formatting
  entirely, but `confidence`/`compression_ratio` floats would have to become scaled integers or
  strings — disruptive to current content shapes.
- **Per-layer Merkle / ObjectHash.** Enables redaction and partial verification; powerful as a future
  direction, heavier than v1 warrants.
- **Schema-order / `serde_json`-compatible canonicalization (the status quo).** Easy for the reference
  implementation, but it is the weakest option for a vendor-neutral standard: every new layer needs a
  field-order rule and extension layers get ambiguous.
