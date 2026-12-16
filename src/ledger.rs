//! Tamper-evident find ledger: a SHA-256 hash chain stored as JSON Lines.
//!
//! Idea borrowed from ML's KEYSTONE13 (signed, chained blocks), simplified to an unkeyed
//! SHA-256 chain so anyone can verify it without a secret.
//!
//! entry = { seq, recorded_at, prev, payload, hash }
//! hash  = SHA-256( canonical JSON of { seq, recorded_at, prev, payload } )
//! prev  = previous entry's hash, or 64 zeros for the first entry.

use crate::policy;
use crate::util::{canonical_json, now_utc, sha256_file, sha256_hex};
use anyhow::{bail, Context, Result};
use serde::Serialize;
use serde_json::{json, Value};
use std::io::Write;
use std::path::Path;

pub const GENESIS: &str = "0000000000000000000000000000000000000000000000000000000000000000";

/// Hash of an entry's signed fields.
pub fn entry_hash(seq: u64, recorded_at: &str, prev: &str, payload: &Value) -> String {
    sha256_hex(canonical_json(&json!({"seq": seq, "recorded_at": recorded_at, "prev": prev, "payload": payload})).as_bytes())
}

#[derive(Debug, Serialize, Clone)]
pub struct VerifyReport {
    pub ledger: String,
    pub ok: bool,
    pub entries: usize,
    /// Hash of the last good entry. Record it somewhere the writer cannot change.
    pub head: String,
    pub problems: Vec<String>,
    pub photos_checked: usize,
    pub note: String,
}

fn read_lines(path: &Path) -> Result<Vec<String>> {
    if !path.exists() {
        return Ok(Vec::new());
    }
    let text = std::fs::read_to_string(path).with_context(|| format!("cannot read ledger {}", path.display()))?;
    Ok(text.lines().map(str::to_string).collect())
}

/// Verify the whole chain. Photo hashes are re-checked when the photo file can be found.
pub fn verify(path: &Path, photos_root: Option<&Path>) -> Result<VerifyReport> {
    let lines = read_lines(path)?;
    let mut problems = Vec::new();
    let mut prev = GENESIS.to_string();
    let mut head = GENESIS.to_string();
    let mut photos_checked = 0;
    let mut count = 0;
    for (i, line) in lines.iter().enumerate() {
        let n = i + 1;
        if line.trim().is_empty() {
            for _ in policy::ledger_entry(1, 0, 0, 0, 0, 0, 0, 0) {
                problems.push(format!("line {n}: blank line inside the ledger"));
            }
            continue;
        }
        count += 1;
        let v: Value = match serde_json::from_str(line) {
            Ok(v) => v,
            Err(e) => {
                for _ in policy::ledger_entry(0, 0, 0, 0, 0, 0, 0, 0) {
                    problems.push(format!("line {n}: not valid JSON ({e})"));
                }
                continue;
            }
        };
        let payload = &v["payload"];
        let (Some(seq), Some(rec), Some(p), Some(h)) =
            (v["seq"].as_u64(), v["recorded_at"].as_str(), v["prev"].as_str(), v["hash"].as_str())
        else {
            for _ in policy::ledger_entry(0, 1, 0, 0, 0, 0, 0, 0) {
                problems.push(format!("line {n}: missing seq, recorded_at, prev or hash"));
            }
            continue;
        };
        let extra = v.as_object().map(|o| o.len()) != Some(5);
        let seq_ok = seq == n as u64;
        let prev_ok = p == prev;
        let hash_ok = entry_hash(seq, rec, p, payload) == h;
        let mut photo_state = 0u8;
        let photo = payload["photo"].as_str().unwrap_or("");
        if let Some(ph) = payload["photo_sha256"].as_str().filter(|_| !photo.is_empty()) {
            let pp = Path::new(photo);
            let resolved = match photos_root {
                Some(root) if pp.is_relative() => root.join(pp),
                _ => pp.to_path_buf(),
            };
            if resolved.is_file() {
                photos_checked += 1;
                let (got, _) = sha256_file(&resolved)?;
                photo_state = if got == ph { 1 } else { 2 };
            }
        }
        for code in policy::ledger_entry(0, 1, 1, extra as u8, seq_ok as u8, prev_ok as u8, hash_ok as u8, photo_state) {
            problems.push(match code {
                4 => format!("line {n}: unexpected extra fields"),
                5 => format!("line {n}: seq is {seq}, expected {n} (an entry was removed, inserted or reordered)"),
                6 => format!("line {n} (seq {seq}): prev link does not match the previous entry's hash (chain broken here)"),
                7 => format!("line {n} (seq {seq}): content does not match its hash (the entry was edited)"),
                _ => format!("line {n} (seq {seq}): photo {photo} has changed since it was logged"),
            });
        }
        prev = h.to_string();
        if problems.is_empty() {
            head = h.to_string();
        }
    }
    Ok(VerifyReport {
        ledger: path.display().to_string(),
        ok: problems.is_empty(),
        entries: count,
        head,
        problems,
        photos_checked,
        note: "A hash chain shows edits, deletions, insertions and reordering. It cannot show that the newest entries were cut off, or that the whole file was rewritten, unless you compare against a head hash you recorded elsewhere.".into(),
    })
}

/// Append one payload. Refuses if the existing ledger does not verify.
pub fn append(path: &Path, payload: Value, recorded_at: Option<&str>) -> Result<Value> {
    if !payload.is_object() {
        bail!("ledger payload must be a JSON object");
    }
    let rep = verify(path, None)?;
    if !rep.ok {
        bail!(
            "refusing to append: ledger {} does not verify: {}",
            path.display(),
            rep.problems.join("; ")
        );
    }
    let seq = rep.entries as u64 + 1;
    let rec = match recorded_at {
        Some(t) => {
            chrono::DateTime::parse_from_rfc3339(t).with_context(|| format!("recorded_at '{t}' is not RFC 3339"))?;
            t.to_string()
        }
        None => now_utc(),
    };
    let prev = rep.head.clone();
    let hash = entry_hash(seq, &rec, &prev, &payload);
    let entry = json!({"seq": seq, "recorded_at": rec, "prev": prev, "payload": payload, "hash": hash});
    if let Some(parent) = path.parent() {
        if !parent.as_os_str().is_empty() {
            std::fs::create_dir_all(parent)?;
        }
    }
    let mut f = std::fs::OpenOptions::new().create(true).append(true).open(path)?;
    writeln!(f, "{}", canonical_json(&entry))?;
    f.sync_all()?;
    Ok(entry)
}

/// Read all entries (no verification).
pub fn entries(path: &Path) -> Result<Vec<Value>> {
    read_lines(path)?
        .iter()
        .filter(|l| !l.trim().is_empty())
        .map(|l| serde_json::from_str(l).context("ledger line is not JSON"))
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn three(dir: &Path) -> std::path::PathBuf {
        let l = dir.join("finds.jsonl");
        for (i, d) in ["tusk", "femur", "feather"].iter().enumerate() {
            append(
                &l,
                json!({"find_id": format!("F-{}", i + 1), "description": d}),
                Some("2026-06-14T18:00:00Z"),
            )
            .unwrap();
        }
        l
    }

    #[test]
    fn clean_chain_verifies_and_is_deterministic() {
        let d = tempfile::tempdir().unwrap();
        let l = three(d.path());
        let r = verify(&l, None).unwrap();
        assert!(r.ok, "{:?}", r.problems);
        assert_eq!(r.entries, 3);
        let e = entries(&l).unwrap();
        assert_eq!(e[0]["prev"], GENESIS);
        assert_eq!(e[1]["prev"], e[0]["hash"]);
        assert_eq!(r.head, e[2]["hash"].as_str().unwrap());
        // same inputs, same hashes
        let d2 = tempfile::tempdir().unwrap();
        assert_eq!(verify(&three(d2.path()), None).unwrap().head, r.head);
    }

    #[test]
    fn detects_edit() {
        let d = tempfile::tempdir().unwrap();
        let l = three(d.path());
        let t = std::fs::read_to_string(&l).unwrap().replace("femur", "humerus");
        std::fs::write(&l, t).unwrap();
        let r = verify(&l, None).unwrap();
        assert!(!r.ok);
        assert!(
            r.problems.iter().any(|p| p.contains("seq 2") && p.contains("edited")),
            "{:?}",
            r.problems
        );
        // and appending to a broken ledger is refused
        assert!(append(&l, json!({"find_id": "F-4"}), None).is_err());
    }

    #[test]
    fn detects_deletion_and_reorder() {
        let d = tempfile::tempdir().unwrap();
        let l = three(d.path());
        let lines: Vec<String> = std::fs::read_to_string(&l).unwrap().lines().map(String::from).collect();
        std::fs::write(
            &l,
            format!(
                "{}
{}
",
                lines[0], lines[2]
            ),
        )
        .unwrap();
        let r = verify(&l, None).unwrap();
        assert!(!r.ok && r.problems.iter().any(|p| p.contains("removed")));
        std::fs::write(
            &l,
            format!(
                "{}
{}
{}
",
                lines[1], lines[0], lines[2]
            ),
        )
        .unwrap();
        assert!(!verify(&l, None).unwrap().ok);
    }

    #[test]
    fn tail_truncation_needs_an_outside_anchor() {
        let d = tempfile::tempdir().unwrap();
        let l = three(d.path());
        let head_before = verify(&l, None).unwrap().head;
        let lines: Vec<String> = std::fs::read_to_string(&l).unwrap().lines().map(String::from).collect();
        std::fs::write(
            &l,
            format!(
                "{}
{}
",
                lines[0], lines[1]
            ),
        )
        .unwrap();
        let r = verify(&l, None).unwrap();
        // honest limit: the shorter chain is internally valid...
        assert!(r.ok);
        // ...but its head no longer matches the head recorded elsewhere.
        assert_ne!(r.head, head_before);
    }

    #[test]
    fn detects_changed_photo() {
        let d = tempfile::tempdir().unwrap();
        let photo = d.path().join("p.jpg");
        std::fs::write(&photo, b"original pixels").unwrap();
        let l = d.path().join("finds.jsonl");
        let (h, _) = sha256_file(&photo).unwrap();
        append(&l, json!({"find_id": "F-1", "photo": "p.jpg", "photo_sha256": h}), None).unwrap();
        assert!(verify(&l, Some(d.path())).unwrap().ok);
        std::fs::write(&photo, b"edited pixels").unwrap();
        let r = verify(&l, Some(d.path())).unwrap();
        assert!(!r.ok && r.problems[0].contains("photo"));
        assert_eq!(r.photos_checked, 1);
    }
}
