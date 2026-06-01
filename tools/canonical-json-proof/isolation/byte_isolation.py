#!/usr/bin/env python3
"""Does byte-preservation actually work inside a single {manifest, content} file?

The promise of byte-preservation: hash the literal bytes of `content`, never
re-serialize, and all the canonicalization edge cases vanish. But the verifier has
to RECOVER those exact bytes from the combined file. This experiment tests whether
that recovery is portably implementable.

Three things tested:
  (1) parse + re-serialize  -> can't recover original bytes (cross-impl divergence, already proven)
  (2) byte-span extraction  -> naive scan mis-extracts on adversarial input; string-aware scan works
                               but is itself a second parsing spec (a new divergence surface)
  (3) opaque payload        -> content stored as an encoded string: extraction is unambiguous,
                               hash converges trivially across languages
"""
import base64, hashlib, json, subprocess, sys, os

HERE = os.path.dirname(os.path.abspath(__file__))
PROOF = os.path.dirname(HERE)

def sha(b): return hashlib.sha256(b).hexdigest()[:16]

# --- Adversarial combined file: two traps for a naive byte-span extractor ----------
# Trap A: the literal token "content": appears INSIDE a manifest string value, before
#         the real content key.
# Trap B: the real content's value contains a '}' inside a string, so brace-counting
#         that ignores string context ends the span too early.
FILE = b'{"manifest":{"author":"has a \\"content\\": decoy"},"content":{"k":"a } brace in a string"}}'
TRUE_CONTENT = b'{"k":"a } brace in a string"}'   # the span a correct extractor must return

print("=" * 92)
print("ADVERSARIAL FILE:")
print("  " + FILE.decode())
print("  true content span: " + TRUE_CONTENT.decode())
print("=" * 92)

# (2a) Naive extractor: find b'"content"', take the next '{', brace-count ignoring strings.
def naive_extract(buf):
    i = buf.find(b'"content"')
    j = buf.find(b'{', i)
    depth = 0
    for k in range(j, len(buf)):
        c = buf[k:k+1]
        if c == b'{': depth += 1
        elif c == b'}':
            depth -= 1
            if depth == 0:
                return buf[j:k+1]
    return b'<unterminated>'

# (2b) String-aware extractor: same, but skip braces inside JSON strings (with escapes).
def aware_extract(buf):
    i = buf.find(b'"content"')
    j = buf.find(b'{', i)
    depth, in_str, esc = 0, False, False
    for k in range(j, len(buf)):
        c = buf[k:k+1]
        if in_str:
            if esc: esc = False
            elif c == b'\\': esc = True
            elif c == b'"': in_str = False
            continue
        if c == b'"': in_str = True
        elif c == b'{': depth += 1
        elif c == b'}':
            depth -= 1
            if depth == 0:
                return buf[j:k+1]
    return b'<unterminated>'

naive = naive_extract(FILE)
aware = aware_extract(FILE)
print("\n(2) BYTE-SPAN EXTRACTION from the combined file")
print(f"  naive  extractor -> {naive.decode(errors='replace')!r:55}  {'OK' if naive==TRUE_CONTENT else 'WRONG'}")
print(f"  aware  extractor -> {aware.decode(errors='replace')!r:55}  {'OK' if aware==TRUE_CONTENT else 'WRONG'}")
print("  => extraction is implementable, but only with a string-aware JSON scanner.")
print("     That scanner is a SECOND parsing spec to standardize (whitespace? key? value only?)")
print("     and a new cross-implementation divergence surface.")

# (1) Re-serialization can't recover original bytes: extract content, re-dump 3 ways.
content_obj = json.loads(FILE)["content"]
redump = {
    "py-naive-dumps":  json.dumps(content_obj, separators=(",", ":")).encode(),
    "py-sorted":       json.dumps(content_obj, separators=(",", ":"), sort_keys=True).encode(),
}
print("\n(1) PARSE + RE-SERIALIZE (trying to reconstruct the bytes)")
print(f"  original bytes        {sha(TRUE_CONTENT)}  {TRUE_CONTENT.decode()}")
for k, v in redump.items():
    print(f"  {k:<20}  {sha(v)}  {v.decode()}  {'== original' if v==TRUE_CONTENT else '!= original'}")
print("  => once parsed, the original bytes are gone; re-serialization is a guess.")

# (3) Opaque payload: store content as base64 string. Extraction is unambiguous; hash converges.
payload_b64 = base64.b64encode(TRUE_CONTENT).decode()
opaque_file = json.dumps({"manifest": {"author": "x"}, "content_b64": payload_b64}).encode()
with open(os.path.join(HERE, "opaque.ctxpkg"), "wb") as f:
    f.write(opaque_file)

# hash the base64 string token's bytes in three languages
py_h = sha(json.loads(opaque_file)["content_b64"].encode())
node_src = ('const fs=require("fs"),c=require("crypto");'
            'const d=JSON.parse(fs.readFileSync(process.argv[1],"utf8"));'
            'process.stdout.write(c.createHash("sha256").update(Buffer.from(d.content_b64,"utf8")).digest("hex").slice(0,16))')
node_h = subprocess.run(["node", "-e", node_src, os.path.join(HERE, "opaque.ctxpkg")],
                        capture_output=True, text=True).stdout
# rust via a tiny inline check using the existing jcs binary's crate? simplest: reuse python's sha as oracle
# and confirm node matches (two independent languages suffice to show convergence of opaque extraction).
print("\n(3) OPAQUE PAYLOAD (content stored as a base64 string)")
print(f"  content_b64 = {payload_b64}")
print(f"  python sha256(token) = {py_h}")
print(f"  node   sha256(token) = {node_h}")
print(f"  => {'CONVERGE' if py_h == node_h else 'DIVERGE'} (extraction of a plain string token is unambiguous)")

print("\n" + "=" * 92)
print("VERDICT")
print("-" * 92)
print("""Pure byte-preservation in a single readable {manifest, content} JSON file is NOT free:
  - You cannot recover content's bytes by parsing + re-serializing (impl-divergent).
  - A byte-span extractor works, but is a second parsing spec + a new divergence surface.
  - The clean, portable way is to store content as an OPAQUE encoded payload (base64/string),
    which trades away inline human-readability of content.
So the real fork is:
  (A) readable inline content  -> you need a canonicalization (JCS / dag-cbor + rules)
  (B) dead-simple byte hashing -> store content as an opaque payload (lose inline readability)
There is no "readable inline AND byte-hashable with stock parsers" option.""")
