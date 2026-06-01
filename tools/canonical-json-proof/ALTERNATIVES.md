# Alternatives to JCS — the solution family, and the question behind it

JCS works, but it's one branch of a family. Picking the right branch requires answering a question
the spec hasn't yet: **what is `content_hash` actually *for*?** The purpose selects the tool.

| If `content_hash` exists to… | …then the right tool is | because |
|---|---|---|
| **detect tampering of *this* package** (integrity on load) | **byte-preservation** (hash the literal content bytes) | no canonicalization needed at all — and every edge case disappears (proven below) |
| **content-address / dedup across producers** (same meaning ⇒ same id) | **JCS** (human-readable) or **dag-cbor** (binary) | you must normalize equivalent-but-different encodings to one form |
| **provenance with redaction / selective disclosure** | **ObjectHash / per-layer Merkle** | structural hashing lets you verify or redact parts |

The spec says verification happens "on every load" and rejects on mismatch — that's **tamper-
detection**, for which byte-preservation is arguably the *correct* answer and JCS is over-engineering.
But the `name:version:content_hash` composite and the registry/dedup direction hint at **content-
addressing**, which does need canonicalization. The spec currently conflates the two. Naming the
purpose dissolves most of the argument.

---

## Family A — Canonicalize JSON text, then hash

**A1. JCS / RFC 8785** *(what we tested)* — UTF-16 key sort, ECMAScript number formatting, minimal
escaping. Human-readable, RFC-standardized, libraries exist. Cost: the ECMAScript number algorithm is
the hard part (our Class C), and it inherits JSON's number/Unicode warts (Class B).

**A2. "Canonical JSON" (TUF / OLPC / Docker Notary)** — sort keys, no whitespace, escape only `"` and
`\`, UTF-8, **and floats are forbidden — integers only.** This deliberately *sidesteps* the entire
float-formatting problem (our worst Class C pain) by banning floats. Battle-tested in The Update
Framework. Cost: no floats means `confidence: 0.85` must become a string or a scaled integer; Unicode
normalization still unaddressed; the spec is less formal than JCS.

> Trade-off in one line: **JCS keeps floats and pays with a hard number algorithm; TUF-canonical bans
> floats and gets trivial number handling.** For context data full of confidence scores, that's a real
> fork.

---

## Family B — Canonical *binary* encodings (the encoding is itself canonical, then hash)

**B1. Deterministic CBOR (RFC 8949 §4.2)** — sorted keys by encoded bytes, shortest-form integers
(**exact 64-bit, no 2⁵³ text issue**), definite lengths, preferred float serialization. Standardized,
multi-language libraries. Binary kills whitespace/escaping ambiguity outright. Cost: not human-
readable; float preferred-serialization (half/single/double) has its own subtlety; preserves the
int-vs-float distinction (`1` ≠ `1.0`), which may be a pro or a con.

**B2. dag-cbor (IPLD / IPFS)** — a strict deterministic CBOR profile used for **content addressing at
internet scale**. Sorted map keys, float64-only, no NaN/Inf. This is literally "the format people use
to hash data into a content id." Strongest binary option; mature libraries. Cost: opinionated
(always float64), IPFS-flavored ecosystem.

**B3. ASN.1 DER** — fully canonical, decades of PKI/X.509 deployment. Bulletproof but schema-heavy and
awkward for free-form JSON. The "overkill but unimpeachable" option.

> ⚠️ **Do NOT use Protocol Buffers or MessagePack for this.** Protobuf serialization is explicitly
> *not* canonical across implementations (its "deterministic" mode is within-implementation only; map
> ordering isn't guaranteed). MessagePack has no official canonical form. Both are traps.

---

## Family C — Structural / semantic hashing (hash the data, not any serialization)

**C1. ObjectHash (Ben Laurie)** — recursive, type-tagged hashing; serialization-independent and
supports redaction (prove a fact without revealing siblings). Niche, fewer libraries, defines its own
float normalization.

**C2. Per-layer Merkle** — hash each layer (`knowledge`, `gotchas`, …) independently and combine.
Enables partial verification ("trust just the policies layer") and cheap diffs. More moving parts.

---

## Family D — Sidestep: byte-preservation *(proven)*

Define `content_hash` over the **literal serialized bytes of `content` as written**. The producer
serializes once; the hash covers those exact bytes; the consumer hashes the same bytes. No
canonicalization, no re-serialization.

**Proof** — all 26 adversarial fixtures, SHA-256-of-raw-bytes, three languages:

```
fixtures=26   divergences=0   crashes=0
(JCS, identical fixtures: 4 divergences + 1 crash)
```

It dodges almost the entire edge-case battery, and here's *why* each one vanishes:

| Edge case | JCS | byte-preservation | reason |
|---|---|---|---|
| number formatting (Class C) | 3-way divergence | gone | numbers are never re-serialized |
| integers > 2⁵³ (B1) | JS rounds | gone | never parsed into a JS number |
| lone surrogate (B3) | 2 crashes | gone | bytes are bytes; nothing decodes them |
| NFC vs NFD (B2) | differ | *still differ* — **correctly** | they are genuinely different bytes |
| null vs absent (B4) | differ | *still differ* — **correctly** | nothing reshapes the data |

The cost is the one thing it gives up: **two producers emitting the same meaning with different
whitespace/key-order get different hashes.** That only matters for cross-producer dedup — *not* for
tamper-detection. Requires the format to delimit `content`'s bytes unambiguously (length-prefix, or
store `content` as an opaque string/base64, or define a hashed byte range).

---

## An orthogonal truth the spec should make explicit

Some Class B findings are **not** about which canonicalization you pick:

- **B1 (2⁵³)** is a *JavaScript-consumer* limitation. Any format — JSON, CBOR, dag-cbor — loses big
  integers the moment a JS client parses them into a `Number`. Only byte-preservation (JS never parses
  the number) or mandated bignum handling escapes it.
- **B2 (normalization) and B4 (null/empty/absent)** are *data-shape* problems. Every approach that
  re-serializes must add explicit rules for them; only pure byte-preservation avoids them, because it
  never reshapes the data.

## Byte-preservation isn't free in a single-file format (proven)

See `isolation/byte_isolation.py` / `ISOLATION_RESULTS.txt`. In a single readable
`{ "manifest": …, "content": … }` file, a verifier cannot recover `content`'s exact bytes from a
stock JSON parser (parsing then re-serializing is implementation-divergent). The options are:

- a **string-aware byte-span scanner** — works, but is a *second* parsing spec to standardize and a
  new cross-implementation divergence surface (a naive scanner mis-extracts on a `}` inside a string); or
- store `content` as an **opaque encoded payload** (base64/string) — extraction becomes unambiguous and
  hashing converges trivially, but inline human-readability of `content` is lost.

So the honest fork: **readable inline content ⇒ you need a canonicalization; dead-simple byte hashing
⇒ content as an opaque payload.** There is no "readable inline *and* byte-hashable with stock parsers."

## Recommendation set

1. **Name the purpose first** — tamper-detection vs. cross-producer identity. The canonicalization
   debate is downstream of it.
2. **If integrity (tamper-detection) is the goal →** byte-preservation, accepting that `content`
   becomes an opaque payload (or that a byte-span rule is standardized).
3. **If cross-producer dedup / readable inline content is the goal →** a canonicalization: **JCS + the
   four normalization rules** documented in [EDGE_CASES.md](EDGE_CASES.md), or **dag-cbor** (binary;
   removes escaping/whitespace ambiguity, integers exact on the wire) if a binary form is acceptable.
