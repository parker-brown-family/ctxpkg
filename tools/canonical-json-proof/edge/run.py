#!/usr/bin/env python3
"""Adversarial edge-case battery against the JCS solution.

For each fixture we run all three independent JCS implementations (Python, Node,
Rust) and record: exact canonical bytes, SHA-256, byte length, or the error if it
crashed. We then report convergence per fixture, and equality across chosen PAIRS
(type collisions, normalization, null-vs-absent, equal-value-different-source).
"""
import json, os, subprocess, hashlib, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
PROOF = os.path.dirname(ROOT)
FX = os.path.join(ROOT, "fixtures"); os.makedirs(FX, exist_ok=True)
RUST = os.path.join(PROOF, "rust_ref/target/debug/jcs")

# name -> raw JSON bytes (authored exactly, so tricky inputs are byte-controlled).
# Strings built via .encode() with explicit escapes to keep this source unambiguous.
FIXTURES = {
    # --- numbers ---
    "float_one":        b"1.0",
    "int_one":          b"1",
    "zero":             b"0",
    "neg_zero_float":   b"-0.0",
    "bigint_2pow53p1":  b"9007199254740993",          # 2^53 + 1, exact only outside f64
    "bigint_in_obj":    b'{"n":9007199254740993}',
    "small_exp":        b"1e-7",
    "small_exp_dec":    b"0.0000001",                 # same value, decimal source
    "large_exp":        b"1e21",
    "large_exp_plain":  b"1000000000000000000000",    # same value, plain source
    "frac_sum":         b"0.30000000000000004",       # 0.1 + 0.2
    "num_100":          b"100",
    "num_1e2":          b"1e2",                        # == 100
    "num_100p0":        b"100.0",                      # == 100
    # --- strings / unicode (explicit JSON escapes in-file) ---
    "controls":         '{"s":"\\u0000\\u0001\\b\\t\\n\\f\\r\\u001f"}'.encode(),
    "lone_surrogate":   '{"s":"\\ud800"}'.encode(),    # unpaired high surrogate
    "nfc_e_acute":      '{"s":"café"}'.encode(),  # é precomposed (NFC)
    "nfd_e_acute":      '{"s":"café"}'.encode(), # e + combining acute (NFD)
    "emoji":            '{"x":"\U0001f512"}'.encode(),
    # --- structure ---
    "obj_null":         b'{"a":1,"b":null}',
    "obj_absent":       b'{"a":1}',
    "obj_empty_arr":    b'{"a":1,"b":[]}',
    "obj_empty_obj":    b'{"a":1,"b":{}}',
    "dup_keys":         b'{"a":1,"a":2}',
    # --- key ordering ---
    "key_digits":       b'{"10":0,"9":0,"2":0,"A":0,"a":0,"_":0}',
    "key_astral":       '{"￿":0,"\U0001f600":0}'.encode(),  # U+FFFF vs U+1F600: UTF-16 vs codepoint sort
}

for name, raw in FIXTURES.items():
    with open(os.path.join(FX, name + ".json"), "wb") as f:
        f.write(raw)

def run(cmd):
    p = subprocess.run(cmd, capture_output=True)
    if p.returncode != 0:
        err = (p.stderr.decode("utf-8", "replace").strip().splitlines() or ["<no stderr>"])
        return None, f"ERR: {err[-1][:55]}"
    out = p.stdout
    return out, hashlib.sha256(out).hexdigest()

results = {}
for name in FIXTURES:
    fx = os.path.join(FX, name + ".json")
    results[name] = {
        "py":   run([sys.executable, os.path.join(PROOF, "impl/jcs_py.py"), fx, ""]),
        "node": run(["node", os.path.join(PROOF, "impl/jcs_node.js"), fx, ""]),
        "rust": run([RUST, fx, ""]),
    }

def show(b):
    if b is None: return ""
    try: return b.decode("utf-8")
    except Exception: return repr(b)

print("=" * 104)
print(f"{'fixture':<18} {'python':<22} {'node':<22} {'rust':<22} verdict")
print("-" * 104)
for name, impls in results.items():
    cells, hashes = {}, set()
    for k, (out, h) in impls.items():
        if out is None: cells[k] = h
        else:
            cells[k] = h[:10] + f"({len(out)}b)"; hashes.add(h)
    errs = [k for k, (o, _) in impls.items() if o is None]
    verdict = ("CRASH: " + ",".join(errs)) if errs else ("converge" if len(hashes) == 1 else f"*** DIVERGE x{len(hashes)} ***")
    print(f"{name:<18} {cells['py']:<22} {cells['node']:<22} {cells['rust']:<22} {verdict}")

print("\n" + "=" * 104)
print("EXACT canonical output per impl (records)")
print("-" * 104)
for name, impls in results.items():
    print(f"\n[{name}]  input={FIXTURES[name].decode('utf-8','replace')}")
    for k in ("py", "node", "rust"):
        out, h = impls[k]
        print(f"   {k:<5} {('  ' + show(out)) if out is not None else h}")

def sig(name):
    return {h for (o, h) in results[name].values() if o is not None}

print("\n" + "=" * 104)
print("PAIR / GROUP comparisons (do these hash the SAME across the board?)")
print("-" * 104)
def cmp_group(label, names):
    per = {}
    for n in names:
        s = sig(n)
        per[n] = ("CRASH" if any(o is None for o, _ in results[n].values())
                  else ("split" if len(s) > 1 else next(iter(s))[:10]))
    vals = [v for v in per.values() if v not in ("CRASH", "split")]
    same = len(set(vals)) <= 1 and "split" not in per.values() and "CRASH" not in per.values()
    print(f"{label:<44} {'SAME' if same else 'DIFFERENT':<10} " + "  ".join(f"{n}={per[n]}" for n in names))

cmp_group("float 1.0  vs  int 1 (type collision)", ["float_one", "int_one"])
cmp_group("-0.0  vs  0", ["neg_zero_float", "zero"])
cmp_group("1e-7  vs  0.0000001 (same value)", ["small_exp", "small_exp_dec"])
cmp_group("1e21  vs  1000...000 (same value)", ["large_exp", "large_exp_plain"])
cmp_group("100  vs  1e2  vs  100.0 (same value)", ["num_100", "num_1e2", "num_100p0"])
cmp_group("NFC e-acute  vs  NFD e-acute", ["nfc_e_acute", "nfd_e_acute"])
cmp_group("{a,b:null}  vs  {a} (absent)", ["obj_null", "obj_absent"])
cmp_group("{a,b:[]}  vs  {a} (absent)", ["obj_empty_arr", "obj_absent"])
