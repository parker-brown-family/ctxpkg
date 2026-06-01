use std::io::Write;
fn main() {
    let args: Vec<String> = std::env::args().collect();
    let path = &args[1];
    let key = args.get(2).filter(|s| !s.is_empty());
    let raw = std::fs::read_to_string(path).unwrap();
    let doc: serde_json::Value = serde_json::from_str(&raw).unwrap();
    let obj = match key { Some(k) => doc.get(k.as_str()).unwrap(), None => &doc };
    // The spec's literal definition: serde_json::to_string(content)
    let s = serde_json::to_string(obj).unwrap();
    use sha2::{Sha256, Digest};
    let mut h = Sha256::new(); h.update(s.as_bytes());
    let digest = h.finalize();
    std::io::stdout().write_all(s.as_bytes()).unwrap();
    eprintln!("[rust:serde_json] bytes={} sha256={:x}", s.as_bytes().len(), digest);
}
