#!/usr/bin/env node
// Independent JS/TS producer: emit "canonical compact JSON" for a content object.
// JSON.stringify is the obvious, universal choice in the JS/TS world (where a
// third-party producer would live). No canonicalization options exist by default.
const fs = require("fs");
const crypto = require("crypto");

const path = process.argv[2];
const key = process.argv[3] || null;

const doc = JSON.parse(fs.readFileSync(path, "utf8"));
const obj = key ? doc[key] : doc;

const s = JSON.stringify(obj); // compact, insertion order, raw UTF-8, integer-floats collapse
const data = Buffer.from(s, "utf8");
process.stdout.write(data);
process.stderr.write(`[node] bytes=${data.length} sha256=${crypto.createHash("sha256").update(data).digest("hex")}\n`);
