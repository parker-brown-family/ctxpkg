#!/usr/bin/env bash
# Reproducible proof: ".ctxpkg content_hash is not reproducible across implementations."
# Requires: python3, node, cargo (offline-cached serde_json + sha2), sha256sum.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p out

hash() { sha256sum "$1" | cut -c1-16; }

echo "Building Rust reference (real serde_json::to_string)..."
cargo build --offline --manifest-path rust_ref/Cargo.toml >/dev/null 2>&1 \
  || cargo build --manifest-path rust_ref/Cargo.toml >/dev/null 2>&1
BIN=rust_ref/target/debug/rust_ref

run_all() { # <fixture> <key> <tag>
  local fx="$1" key="$2" tag="$3"
  python3 impl/py_canon.py "$fx" "$key" naive   > "out/$tag.py-naive.json"   2>/dev/null
  python3 impl/py_canon.py "$fx" "$key" careful > "out/$tag.py-careful.json" 2>/dev/null
  node    impl/node_canon.js "$fx" "$key"        > "out/$tag.node.json"       2>/dev/null
  "$BIN"  "$fx" "$key"                           > "out/$tag.rust.json"       2>/dev/null
  echo "  python-naive      $(hash out/$tag.py-naive.json)   $(wc -c <out/$tag.py-naive.json) bytes"
  echo "  python-careful    $(hash out/$tag.py-careful.json)   $(wc -c <out/$tag.py-careful.json) bytes"
  echo "  rust serde_json   $(hash out/$tag.rust.json)   $(wc -c <out/$tag.rust.json) bytes"
  echo "  node JSON.stringify $(hash out/$tag.node.json)   $(wc -c <out/$tag.node.json) bytes"
  echo "  => distinct hashes: $(sha256sum out/$tag.*.json | awk '{print $1}' | sort -u | wc -l) / 4"
}

echo; echo "== Fixture A: synthetic (sorted-key, integer-float, and non-ASCII axes) =="
run_all fixtures/synthetic.json "" syn
echo; echo "== Fixture B: the spec's real example, content object =="
run_all fixtures/security-review-1.2.0.ctxpkg content ex

echo; echo "== Reverse-engineered de-facto canonical form (what serde_json::to_string emits) =="
echo "  sorted keys + ryu floats (1.0 stays 1.0) + raw UTF-8 + no whitespace"
echo "  python-careful matches rust:  $([ "$(hash out/syn.py-careful.json)" = "$(hash out/syn.rust.json)" ] && echo YES || echo no)"
echo "  node can match rust:          NO  (JSON.stringify collapses 1.0 -> 1, no opt-out)"

echo; echo "== Secondary: does the shipped example self-verify? =="
echo "  published content_hash: $(python3 -c 'import json;print(json.load(open("fixtures/security-review-1.2.0.ctxpkg"))["manifest"]["integrity"]["content_hash"])')"
echo "  published byte_size:    $(python3 -c 'import json;print(json.load(open("fixtures/security-review-1.2.0.ctxpkg"))["manifest"]["integrity"]["byte_size"])')  (file is $(wc -c <fixtures/security-review-1.2.0.ctxpkg) bytes on disk)"

echo; echo "================= PROPOSED FIX: JCS / RFC 8785 ================="
cargo build --offline --manifest-path rust_ref/Cargo.toml --bin jcs >/dev/null 2>&1 \
  || cargo build --manifest-path rust_ref/Cargo.toml --bin jcs >/dev/null 2>&1
JCS=rust_ref/target/debug/jcs
solve() { # <fixture> <key> <tag>
  local fx="$1" key="$2" tag="$3"
  python3 impl/jcs_py.py   "$fx" "$key" > "out/$tag.jcs-py.json"   2>/dev/null
  node    impl/jcs_node.js "$fx" "$key" > "out/$tag.jcs-node.json" 2>/dev/null
  "$JCS"  "$fx" "$key"                  > "out/$tag.jcs-rust.json"  2>/dev/null
  local n; n=$(sha256sum out/$tag.jcs-*.json | awk '{print $1}' | sort -u | wc -l)
  echo "  $tag: py=$(hash out/$tag.jcs-py.json) node=$(hash out/$tag.jcs-node.json) rust=$(hash out/$tag.jcs-rust.json)  => $([ "$n" = 1 ] && echo 'ALL IDENTICAL (incl. Node)' || echo "MISMATCH ($n distinct)")"
}
solve fixtures/synthetic.json "" syn
solve fixtures/security-review-1.2.0.ctxpkg content ex
echo "  canonical form: $(cat out/syn.jcs-py.json)"
