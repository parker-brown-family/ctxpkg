// JCS (RFC 8785) canonicalization, Rust. The reference's own language — but using
// a JCS rule instead of raw serde_json::to_string, so it can MATCH the others.
use std::io::Write;
use serde_json::Value;
use sha2::{Sha256, Digest};

fn es6_num(n: &serde_json::Number) -> String {
    if let Some(u) = n.as_u64() { return u.to_string(); }
    if let Some(i) = n.as_i64() { return i.to_string(); }
    let f = n.as_f64().unwrap();
    if f.fract() == 0.0 && f.abs() < 1e21 {
        format!("{}", f as i64)            // integer-valued double -> "1", not "1.0"
    } else {
        format!("{}", f)                   // Rust Display is shortest round-trip
    }
}

fn enc_str(s: &str) -> String {
    serde_json::to_string(&Value::String(s.to_string())).unwrap() // escapes ",\,controls; raw UTF-8
}

fn canon(v: &Value) -> String {
    match v {
        Value::Null => "null".into(),
        Value::Bool(b) => b.to_string(),
        Value::Number(n) => es6_num(n),
        Value::String(s) => enc_str(s),
        Value::Array(a) => format!("[{}]", a.iter().map(canon).collect::<Vec<_>>().join(",")),
        Value::Object(m) => {
            let mut keys: Vec<&String> = m.keys().collect();
            keys.sort_by(|a, b| a.encode_utf16().cmp(b.encode_utf16())); // UTF-16 code-unit order
            let body = keys.iter()
                .map(|k| format!("{}:{}", enc_str(k), canon(&m[*k])))
                .collect::<Vec<_>>().join(",");
            format!("{{{}}}", body)
        }
    }
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let raw = std::fs::read_to_string(&args[1]).unwrap();
    let doc: Value = serde_json::from_str(&raw).unwrap();
    let obj = match args.get(2).filter(|s| !s.is_empty()) {
        Some(k) => doc.get(k.as_str()).unwrap(), None => &doc };
    let s = canon(obj);
    let mut h = Sha256::new(); h.update(s.as_bytes());
    std::io::stdout().write_all(s.as_bytes()).unwrap();
    eprintln!("[jcs:rust] bytes={} sha256={:x}", s.as_bytes().len(), h.finalize());
}
