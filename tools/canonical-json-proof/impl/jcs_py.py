#!/usr/bin/env python3
"""JCS (RFC 8785) canonicalization, Python. Independent producer #1.

Rules exercised: sort object keys by UTF-16 code units; ES6 number formatting
(integer-valued doubles lose the trailing .0); minimal string escaping with raw
UTF-8 (reuse json.dumps for a single string, which matches JS/serde escaping).
"""
import json, sys, hashlib

def es6_num(n):
    if isinstance(n, bool):
        return "true" if n else "false"
    if isinstance(n, int):
        return str(n)
    # float: ES6 Number->String collapses integer-valued doubles
    if n == int(n) and abs(n) < 1e21:
        return str(int(n))
    return repr(n)  # Python repr is shortest round-trip, matching ES6 for normal magnitudes

def enc_str(s):
    return json.dumps(s, ensure_ascii=False)  # escapes ", \, controls; raw UTF-8 otherwise

def canon(o):
    if o is None:
        return "null"
    if isinstance(o, bool):
        return "true" if o else "false"
    if isinstance(o, str):
        return enc_str(o)
    if isinstance(o, (int, float)):
        return es6_num(o)
    if isinstance(o, list):
        return "[" + ",".join(canon(x) for x in o) + "]"
    if isinstance(o, dict):
        items = sorted(o.items(), key=lambda kv: kv[0].encode("utf-16-be"))
        return "{" + ",".join(enc_str(k) + ":" + canon(v) for k, v in items) + "}"
    raise TypeError(type(o))

path = sys.argv[1]
key = sys.argv[2] if len(sys.argv) > 2 else None
doc = json.load(open(path, "rb"))
obj = doc[key] if key else doc
s = canon(obj)
data = s.encode("utf-8")
sys.stdout.buffer.write(data)
sys.stderr.write(f"[jcs:py] bytes={len(data)} sha256={hashlib.sha256(data).hexdigest()}\n")
