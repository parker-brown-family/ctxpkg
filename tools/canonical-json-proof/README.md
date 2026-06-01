# Is `.ctxpkg`'s `content_hash` reproducible across implementations?

**A small, reproducible experiment.** Run `./prove.sh`.

## TL;DR

`.ctxpkg` defines `content_hash` as `SHA-256 of serde_json::to_string(content)` and verifies it
on every load. But **"canonical compact JSON" is never specified**, so independent producers
serialize the same `content` to different bytes and compute different hashes. Result: a producer
not built on Rust's `serde_json` generally **cannot create a package that verifies** — which
undercuts the format's headline property, "verifiable by any agent."

Same logical content, four good-faith implementations, **three different SHA-256 values**:

| Implementation | `content` → bytes | matches reference? |
|---|---|---|
| Rust `serde_json::to_string` (the spec's mechanism) | `{"a_label":"café","b_ratio":1.0,…}` | — (reference) |
| Python, careful (`sort_keys`, `ensure_ascii=False`, compact) | identical | ✅ but only by guessing 3 options |
| Python, naive (`json.dumps(x, separators=(",",":"))`) | `{"b_ratio":1.0,…,"café"…}` | ❌ |
| Node `JSON.stringify` | `{"b_ratio":1,…}` | ❌ **and cannot be fixed** |

## Thesis (falsifiable)

> Because the spec does not define a language-neutral canonicalization, two good-faith
> implementations serialize identical `content` to different bytes and therefore compute
> different `content_hash` / `sha256`. A non-`serde_json` producer cannot reliably emit a
> verifying package. If all implementations produce identical bytes, the thesis is falsified.

## Method

`content` is parsed, then re-serialized as "canonical compact JSON" by each implementation using
that ecosystem's obvious choice — no shared canonicalization library, because the spec mandates none.

- **Rust** — real `serde_json` crate, literally `serde_json::to_string(&content)` (`rust_ref/`).
- **Python** — `json.dumps`, both the naive compact form and a careful "trying-to-be-canonical" form.
- **Node** — `JSON.stringify` (the universal choice; where a TypeScript producer would live).

Two fixtures: `synthetic.json` isolates the three divergence axes; the spec's own
`security-review-1.2.0.ctxpkg` shows behavior on real data.

## Results

### Fixture A — synthetic: **3 distinct hashes / 4 implementations**

```
python-naive        a792589eb1aee5a5   92 bytes
python-careful      09da01adb69d740e   80 bytes
rust serde_json     09da01adb69d740e   80 bytes   <- careful-python matches reference
node JSON.stringify ece70e8cfb0bcdfe   76 bytes
```

Exactly the three predicted divergences, all firing:

| Axis | Rust / careful-Python | naive-Python | Node |
|---|---|---|---|
| key order | **sorted** (`a_label` first) | insertion | insertion |
| `1.0` (integer-valued float) | `1.0` | `1.0` | **`1`** |
| `café`, `🔒` | raw UTF-8 | **`é`, `🔒`** | raw UTF-8 |

### Fixture B — the real example's `content`: **2 distinct hashes / 4**

```
python-naive        7fbc53711d5bf083   |  rust serde_json   8a7f5b8fe53b00c6
node JSON.stringify 7fbc53711d5bf083   |  python-careful    8a7f5b8fe53b00c6
```

Only the *ordering* axis fires here, because this content is ASCII-only with no integer-valued
floats. **This is the dangerous part:** a producer can pass its tests on simple content and
silently start failing verification the first time a fact contains an emoji or a `1.0`.

## What "canonical compact JSON" actually means today

It is the *behavior of one library*, undocumented in the spec, and must be reverse-engineered:

> sorted keys (serde_json `Value` = `BTreeMap`) · ryu float formatting (`1.0` stays `1.0`) ·
> raw UTF-8, no `\u` escaping · no whitespace

A careful Python dev *can* hit it (proven above) — but only by guessing all three non-obvious
options. **Node's `JSON.stringify` cannot**, because it collapses `1.0 → 1` with no opt-out. The
most common JSON encoder in the agent-tooling world is structurally locked out.

(Deeper still: `serde_json::to_string` orders keys by *Rust type* — a `BTreeMap`/`Value` sorts,
but a `struct` serializes in field-declaration order. So the canonical bytes can depend on a Rust
type that never appears on the wire. Not exercised here, but worth pinning down.)

## Secondary finding

The spec's only example doesn't self-verify: `integrity.content_hash` and `sha256` are the literal
string `"example-hash-not-for-production"`, and `byte_size` is `2048` against a 4303-byte file. Per
the spec ("rejected if any check fails"), a compliant loader rejects the reference example.

## The fix — also proven

Pin a language-neutral canonicalization. **[JCS — RFC 8785](https://www.rfc-editor.org/rfc/rfc8785)**
defines key ordering (UTF-16 code units), number formatting (ECMAScript), and string escaping. We
implemented JCS independently in all three languages and re-ran the experiment:

| Fixture | Python-JCS | Node-JCS | Rust-JCS | |
|---|---|---|---|---|
| synthetic | `1d5dfd613693…` | `1d5dfd613693…` | `1d5dfd613693…` | **identical** |
| real example | `8a7f5b8fe53b…` | `8a7f5b8fe53b…` | `8a7f5b8fe53b…` | **identical** |

Canonical form of the synthetic fixture, byte-identical across all three:

```
{"a_label":"café","b_ratio":1,"lock":"🔒","nested":{"m":1000000,"z":2.5}}
```

The crucial part: **Node now matches.** The encoder that was structurally locked out under the current
rule produces the identical hash under JCS, because JCS adopts ECMAScript number semantics (`1.0 → 1`)
rather than serde_json's. The fix is "adopt a standard everyone can produce," not "imitate one library."

Recommendation: describe `content_hash` in terms of JCS, with `serde_json` named as *one conforming
mechanism*. Implementers then use vetted JCS libraries (`json-canon`/`serde_jcs` for Rust, `canonicaljson`
for Python/JS) instead of hand-rolling — the hand-rolls here are only to prove convergence.

### Honest caveats (still for discussion)

- **JCS normalizes `1.0 → 1`** (integer-valued floats collapse) and is exact only for numbers within
  IEEE-754 double range (no exact integers > 2^53). Fine for context data (confidences, counts, line
  numbers, ratios) — but the spec should say so.
- **JCS does *not* fix `exported_at`-in-hash.** Identical knowledge exported at two times still hashes
  differently, because the timestamp lives inside `content`. Separate decision: exclude generated
  timestamps from the canonical content, or accept it. Orthogonal to canonicalization.

## But JCS alone isn't sufficient — we attacked it

We ran 26 adversarial fixtures against the JCS fix across all three languages. It converges on the
common case, but four things still need explicit spec rules (integers > 2⁵³, Unicode normalization,
lone surrogates, null-vs-empty-vs-absent), and number→string formatting is an implementer trap that
breaks naive hand-rolls. Full proof and records: **[EDGE_CASES.md](EDGE_CASES.md)**.

## JCS is one branch — there are alternatives

"Canonical JSON" is a family. The right choice depends on what `content_hash` is *for* (tamper-
detection vs. cross-producer dedup vs. redaction). One alternative — **byte-preservation** (hash the
literal content bytes, never re-serialize) — makes all 26 edge cases vanish (proven: 0 divergences,
0 crashes), at the cost of cross-producer dedup. Full comparison incl. TUF-canonical-JSON, deterministic
CBOR, dag-cbor, ObjectHash: **[ALTERNATIVES.md](ALTERNATIVES.md)**.

## Reproduce

```bash
./prove.sh          # problem + JCS fix, all impls, both fixtures (records -> PROOF_RESULTS.txt)
python3 edge/run.py # 26-fixture adversarial edge battery         (records -> EDGE_RESULTS.txt)
```
