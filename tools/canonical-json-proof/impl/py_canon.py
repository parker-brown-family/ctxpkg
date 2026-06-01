#!/usr/bin/env python3
"""Independent Python producer: emit 'canonical compact JSON' for a content object.

The spec only says: content_hash = SHA-256 of serde_json::to_string(content),
"canonical compact JSON". A Python implementer has no canonicalization library
mandated, so they pick the obvious compact form. We show two good-faith choices.
"""
import json, sys, hashlib

path = sys.argv[1]
key = sys.argv[2] if len(sys.argv) > 2 else None
variant = sys.argv[3] if len(sys.argv) > 3 else "naive"

with open(path, "rb") as f:
    doc = json.load(f)
obj = doc[key] if key else doc

if variant == "naive":
    # The most common "compact JSON" incantation in Python.
    s = json.dumps(obj, separators=(",", ":"))
elif variant == "careful":
    # A diligent implementer trying to be "canonical": sort keys, real UTF-8.
    s = json.dumps(obj, separators=(",", ":"), ensure_ascii=False, sort_keys=True)
else:
    raise SystemExit(f"unknown variant {variant}")

data = s.encode("utf-8")
sys.stdout.buffer.write(data)
sys.stderr.write(f"[py:{variant}] bytes={len(data)} sha256={hashlib.sha256(data).hexdigest()}\n")
