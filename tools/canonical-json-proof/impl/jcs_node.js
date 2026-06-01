#!/usr/bin/env node
// JCS (RFC 8785) canonicalization, Node. Independent producer #2 — the one that
// JSON.stringify locked out before. Default Array.sort() is UTF-16 code-unit order
// (== JCS); String(number) is ES6 number formatting (== JCS); JSON.stringify(str)
// gives JCS-compatible string escaping with raw UTF-8.
const fs = require("fs"), crypto = require("crypto");

function canon(o) {
  if (o === null) return "null";
  const t = typeof o;
  if (t === "boolean") return String(o);
  if (t === "number") return String(o);          // ES6: 1.0 -> "1", 2.5 -> "2.5"
  if (t === "string") return JSON.stringify(o);
  if (Array.isArray(o)) return "[" + o.map(canon).join(",") + "]";
  const keys = Object.keys(o).sort();             // UTF-16 code-unit order
  return "{" + keys.map(k => JSON.stringify(k) + ":" + canon(o[k])).join(",") + "}";
}

const path = process.argv[2], key = process.argv[3] || null;
const doc = JSON.parse(fs.readFileSync(path, "utf8"));
const obj = key ? doc[key] : doc;
const data = Buffer.from(canon(obj), "utf8");
process.stdout.write(data);
process.stderr.write(`[jcs:node] bytes=${data.length} sha256=${crypto.createHash("sha256").update(data).digest("hex")}\n`);
