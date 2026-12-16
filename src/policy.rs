//! Recipe Box decision policies.
//!
//! Every yes/no decision the engine makes is a small function of small integers, so the same
//! decisions can be made identically by the Rust, Python and SCRAWL editions. The SCRAWL edition
//! runs scrawl/*.scrawl on the rosetta 1.4.0 VM; 'recipe policy-table' prints every case so the
//! three can be compared exhaustively (scrawl/check_scrawl.py).

/// What to do with a step.
/// kind: 1 utensil, 2 prompt, other unknown. backend: 2 OpenAI-compatible, anything else manual.
/// Returns 0 skip (already cooked), 1 run utensil, 2 write prompt and wait, 3 call the API, 4 unknown kind.
pub fn step_action(kind: u8, backend: u8, has_output: u8) -> u8 {
    if has_output != 0 {
        return 0;
    }
    match kind {
        1 => 1,
        2 => {
            if backend == 2 {
                3
            } else {
                2
            }
        }
        _ => 4,
    }
}

/// Is a template reference allowed?
/// head: 1 ingredients, 2 files, 3 steps, 4 recipe, other unknown. shape_ok: the reference names a real
/// thing of that kind. context: 1 utensil argument, 2 prompt. target (steps only): 0 not an earlier step,
/// 1 earlier utensil step, 2 earlier prompt step.
/// Returns 0 ok, 1 undeclared ingredient, 2 bad files reference, 3 not an earlier step,
/// 4 AI output fed into a utensil, 5 bad recipe reference, 6 unknown head.
pub fn ref_check(head: u8, shape_ok: u8, context: u8, target: u8) -> u8 {
    match head {
        1 => {
            if shape_ok != 0 {
                0
            } else {
                1
            }
        }
        2 => {
            if shape_ok != 0 {
                0
            } else {
                2
            }
        }
        3 => match target {
            0 => 3,
            2 if context == 1 => 4,
            _ => 0,
        },
        4 => {
            if shape_ok != 0 {
                0
            } else {
                5
            }
        }
        _ => 6,
    }
}

/// Problems with one ledger line, in reporting order.
/// photo: 0 not checked, 1 matches, 2 changed. Codes: 1 blank line, 2 not JSON, 3 missing fields,
/// 4 extra fields, 5 wrong seq, 6 broken prev link, 7 content edited, 8 photo changed.
#[allow(clippy::too_many_arguments)]
pub fn ledger_entry(blank: u8, parse_ok: u8, fields_ok: u8, extra: u8, seq_ok: u8, prev_ok: u8, hash_ok: u8, photo: u8) -> Vec<u8> {
    if blank != 0 {
        return vec![1];
    }
    if parse_ok == 0 {
        return vec![2];
    }
    if fields_ok == 0 {
        return vec![3];
    }
    let mut v = Vec::new();
    if extra != 0 {
        v.push(4);
    }
    if seq_ok == 0 {
        v.push(5);
    }
    if prev_ok == 0 {
        v.push(6);
    }
    if hash_ok == 0 {
        v.push(7);
    }
    if photo >= 2 {
        v.push(8);
    }
    v
}

/// Verdict on one ZIP entry while unpacking.
/// Returns 9 skip (the manifest or a directory), 1 unsafe path, 2 symlink, 3 not in manifest,
/// 4 wrong size, 5 wrong hash, 6 duplicate, 0 accept.
#[allow(clippy::too_many_arguments)]
pub fn bundle_entry(is_manifest: u8, safe_dir: u8, path_safe: u8, symlink: u8, listed: u8, size_ok: u8, hash_ok: u8, duplicate: u8) -> u8 {
    if is_manifest != 0 || safe_dir != 0 {
        9
    } else if path_safe == 0 {
        1
    } else if symlink != 0 {
        2
    } else if listed == 0 {
        3
    } else if size_ok == 0 {
        4
    } else if hash_ok == 0 {
        5
    } else if duplicate != 0 {
        6
    } else {
        0
    }
}

/// Whole-bundle gate. Returns 1 pinned hash mismatch, 2 unknown format, 3 files missing,
/// 4 target folder not empty (and no --force), 0 go.
pub fn unpack_gate(expect_given: u8, expect_ok: u8, format_ok: u8, all_present: u8, target_nonempty: u8, force: u8) -> u8 {
    if expect_given != 0 && expect_ok == 0 {
        1
    } else if format_ok == 0 {
        2
    } else if all_present == 0 {
        3
    } else if target_nonempty != 0 && force == 0 {
        4
    } else {
        0
    }
}

/// Every case of every policy, as JSON lines: {"in":[...],"out":[...],"policy":"..."}.
pub fn table() -> Vec<String> {
    let mut rows = Vec::new();
    let mut push = |name: &str, inp: Vec<u8>, out: Vec<u8>| {
        rows.push(serde_json::json!({"policy": name, "in": inp, "out": out}).to_string());
    };
    for kind in 0..=3u8 {
        for backend in 1..=3u8 {
            for h in 0..=1u8 {
                push("step_action", vec![kind, backend, h], vec![step_action(kind, backend, h)]);
            }
        }
    }
    for head in 0..=5u8 {
        for shape in 0..=1u8 {
            for ctx in 1..=2u8 {
                for target in 0..=2u8 {
                    push(
                        "ref_check",
                        vec![head, shape, ctx, target],
                        vec![ref_check(head, shape, ctx, target)],
                    );
                }
            }
        }
    }
    for bits in 0..128u8 {
        for photo in 0..=2u8 {
            let b: Vec<u8> = (0..7).map(|i| (bits >> i) & 1).collect();
            let out = ledger_entry(b[0], b[1], b[2], b[3], b[4], b[5], b[6], photo);
            let mut inp = b.clone();
            inp.push(photo);
            push("ledger_entry", inp, out);
        }
    }
    for bits in 0..=255u8 {
        let b: Vec<u8> = (0..8).map(|i| (bits >> i) & 1).collect();
        push(
            "bundle_entry",
            b.clone(),
            vec![bundle_entry(b[0], b[1], b[2], b[3], b[4], b[5], b[6], b[7])],
        );
    }
    for bits in 0..64u8 {
        let b: Vec<u8> = (0..6).map(|i| (bits >> i) & 1).collect();
        push("unpack_gate", b.clone(), vec![unpack_gate(b[0], b[1], b[2], b[3], b[4], b[5])]);
    }
    rows
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn policies_match_their_documentation() {
        assert_eq!(step_action(1, 1, 1), 0);
        assert_eq!(step_action(2, 1, 0), 2);
        assert_eq!(step_action(2, 2, 0), 3);
        assert_eq!(step_action(7, 2, 0), 4);
        assert_eq!(ref_check(3, 1, 1, 2), 4);
        assert_eq!(ref_check(3, 1, 2, 2), 0);
        assert_eq!(ref_check(9, 1, 1, 1), 6);
        assert_eq!(ledger_entry(0, 1, 1, 1, 0, 1, 0, 2), vec![4, 5, 7, 8]);
        assert_eq!(ledger_entry(0, 0, 0, 1, 0, 0, 0, 2), vec![2]);
        assert_eq!(bundle_entry(0, 0, 1, 0, 1, 1, 1, 0), 0);
        assert_eq!(bundle_entry(0, 0, 0, 1, 0, 0, 0, 0), 1);
        assert_eq!(unpack_gate(1, 0, 0, 0, 1, 0), 1);
        assert_eq!(unpack_gate(0, 0, 1, 1, 1, 1), 0);
    }

    #[test]
    fn table_covers_every_case() {
        assert_eq!(table().len(), 24 + 72 + 384 + 256 + 64);
    }
}
