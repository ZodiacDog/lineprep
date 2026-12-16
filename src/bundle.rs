//! Share bundles (recipebox-bundle/1): a ZIP holding MANIFEST.json, the recipe, and
//! optionally the dish, with every file's SHA-256 checked on unpack.

use crate::policy;
use crate::recipe::LoadedRecipe;
use crate::util::{now_utc, sha256_hex};
use anyhow::{anyhow, bail, Context, Result};
use serde::{Deserialize, Serialize};
use std::collections::BTreeMap;
use std::io::{Read, Write};
use std::path::{Component, Path, PathBuf};

pub const BUNDLE_FORMAT: &str = "recipebox-bundle/1";
const MAX_FILE: u64 = 256 * 1024 * 1024;
const MAX_TOTAL: u64 = 1024 * 1024 * 1024;

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct FileEntry {
    pub path: String,
    pub sha256: String,
    pub bytes: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Manifest {
    pub format: String,
    pub created_at: String,
    pub made_with: String,
    pub recipe_id: String,
    pub recipe_version: String,
    pub recipe_name: String,
    pub includes_dish: bool,
    pub files: Vec<FileEntry>,
}

/// Is this a safe, relative, forward-slash bundle path?
pub fn safe_bundle_path(p: &str) -> bool {
    !p.is_empty()
        && !p.starts_with('/')
        && !p.contains('\\')
        && !p.contains(':')
        && Path::new(p).components().all(|c| matches!(c, Component::Normal(_)))
}

fn collect(dir: &Path, rel: &str, out: &mut BTreeMap<String, Vec<u8>>) -> Result<()> {
    let mut kids: Vec<_> = std::fs::read_dir(dir)?.filter_map(|e| e.ok()).collect();
    kids.sort_by_key(|e| e.file_name());
    for e in kids {
        let name = e.file_name().to_string_lossy().into_owned();
        if name.starts_with('.') {
            continue;
        }
        let ft = std::fs::symlink_metadata(e.path())?.file_type();
        let r = format!("{rel}/{name}");
        if ft.is_symlink() {
            bail!("refusing to pack symlink {}", e.path().display());
        } else if ft.is_dir() {
            collect(&e.path(), &r, out)?;
        } else if ft.is_file() {
            out.insert(r, std::fs::read(e.path())?);
        }
    }
    Ok(())
}

/// What to put in a bundle.
pub struct PackInput<'a> {
    pub recipe: &'a LoadedRecipe,
    /// A finished dish (JSON value) and its Markdown plating, if sharing the dish too.
    pub dish: Option<(serde_json::Value, String)>,
    /// Extra files (e.g. the find ledger, photos), stored under dish/files/<name>.
    pub extra: Vec<PathBuf>,
}

/// Write a bundle. Returns (manifest, manifest SHA-256).
pub fn pack(input: &PackInput, out: &Path) -> Result<(Manifest, String)> {
    let mut files = BTreeMap::new();
    collect(&input.recipe.dir, "recipe", &mut files)?;
    if let Some((dish, md)) = &input.dish {
        files.insert("dish/dish.json".into(), serde_json::to_vec_pretty(dish)?);
        files.insert("dish/dish.md".into(), md.clone().into_bytes());
    }
    if !input.extra.is_empty() && input.dish.is_none() {
        bail!("extra files are part of a dish; pass --dish <session> too");
    }
    for p in &input.extra {
        let name = p
            .file_name()
            .ok_or_else(|| anyhow!("bad file {}", p.display()))?
            .to_string_lossy()
            .into_owned();
        let key = format!("dish/files/{name}");
        if files.contains_key(&key) {
            bail!("two extra files are both named {name}");
        }
        files.insert(key, std::fs::read(p).with_context(|| format!("cannot read {}", p.display()))?);
    }
    let manifest = Manifest {
        format: BUNDLE_FORMAT.into(),
        created_at: now_utc(),
        made_with: crate::TOOL_VERSION.into(),
        recipe_id: input.recipe.recipe.id.clone(),
        recipe_version: input.recipe.recipe.version.clone(),
        recipe_name: input.recipe.recipe.name.clone(),
        includes_dish: input.dish.is_some(),
        files: files
            .iter()
            .map(|(p, b)| FileEntry {
                path: p.clone(),
                sha256: sha256_hex(b),
                bytes: b.len() as u64,
            })
            .collect(),
    };
    let mbytes = serde_json::to_vec_pretty(&manifest)?;
    let mhash = sha256_hex(&mbytes);
    if let Some(parent) = out.parent() {
        if !parent.as_os_str().is_empty() {
            std::fs::create_dir_all(parent)?;
        }
    }
    let f = std::fs::File::create(out).with_context(|| format!("cannot create {}", out.display()))?;
    let mut zw = zip::ZipWriter::new(f);
    let opts = zip::write::SimpleFileOptions::default()
        .compression_method(zip::CompressionMethod::Deflated)
        .unix_permissions(0o644);
    zw.start_file("MANIFEST.json", opts)?;
    zw.write_all(&mbytes)?;
    for (p, b) in &files {
        zw.start_file(p.as_str(), opts)?;
        zw.write_all(b)?;
    }
    zw.finish()?;
    Ok((manifest, mhash))
}

#[derive(Debug)]
pub struct UnpackReport {
    pub manifest: Manifest,
    pub manifest_sha256: String,
    pub written: Vec<PathBuf>,
}

/// Verify a bundle completely, then write it. Nothing is written unless every check passes.
pub fn unpack(bundle: &Path, to: &Path, expect: Option<&str>, force: bool) -> Result<UnpackReport> {
    let f = std::fs::File::open(bundle).with_context(|| format!("cannot open {}", bundle.display()))?;
    let mut za = zip::ZipArchive::new(f).context("not a valid .recipebox (ZIP) file")?;
    let mbytes = {
        let mut m = za.by_name("MANIFEST.json").context("bundle has no MANIFEST.json")?;
        let mut b = Vec::new();
        m.by_ref().take(4 * 1024 * 1024).read_to_end(&mut b)?;
        b
    };
    let mhash = sha256_hex(&mbytes);
    let expect_ok = expect.map(|e| e.eq_ignore_ascii_case(&mhash)).unwrap_or(true);
    if policy::unpack_gate(expect.is_some() as u8, expect_ok as u8, 1, 1, 0, 0) == 1 {
        bail!(
            "manifest SHA-256 is {mhash}, but you expected {}: this is not the bundle you were sent",
            expect.unwrap_or("")
        );
    }
    let manifest: Manifest = serde_json::from_slice(&mbytes).context("MANIFEST.json is not valid")?;
    if policy::unpack_gate(
        expect.is_some() as u8,
        expect_ok as u8,
        (manifest.format == BUNDLE_FORMAT) as u8,
        1,
        0,
        0,
    ) == 2
    {
        bail!("bundle format '{}' is not {BUNDLE_FORMAT}", manifest.format);
    }
    let mut expected: BTreeMap<&str, &FileEntry> = BTreeMap::new();
    let mut total = 0u64;
    for fe in &manifest.files {
        if !safe_bundle_path(&fe.path) {
            bail!("unsafe path in manifest: {}", fe.path);
        }
        if fe.bytes > MAX_FILE {
            bail!("{} is larger than the {MAX_FILE}-byte limit", fe.path);
        }
        total += fe.bytes;
        if expected.insert(fe.path.as_str(), fe).is_some() {
            bail!("duplicate path in manifest: {}", fe.path);
        }
    }
    if total > MAX_TOTAL {
        bail!("bundle is larger than the {MAX_TOTAL}-byte limit");
    }
    let mut contents: BTreeMap<String, Vec<u8>> = BTreeMap::new();
    for i in 0..za.len() {
        let mut zf = za.by_index(i)?;
        let name = zf.name().to_string();
        let is_manifest = name == "MANIFEST.json";
        let safe_dir = zf.is_dir() && safe_bundle_path(name.trim_end_matches('/'));
        let path_safe = safe_bundle_path(&name);
        let symlink = zf.unix_mode().map(|m| m & 0o170000 == 0o120000).unwrap_or(false);
        let fe = expected.get(name.as_str()).copied();
        let mut data = Vec::new();
        let (mut size_ok, mut hash_ok) = (false, false);
        if let (false, false, true, false, Some(fe)) = (is_manifest, safe_dir, path_safe, symlink, fe) {
            zf.by_ref().take(fe.bytes + 1).read_to_end(&mut data)?;
            size_ok = data.len() as u64 == fe.bytes;
            hash_ok = size_ok && sha256_hex(&data) == fe.sha256;
        }
        let duplicate = contents.contains_key(&name);
        match policy::bundle_entry(
            is_manifest as u8,
            safe_dir as u8,
            path_safe as u8,
            symlink as u8,
            fe.is_some() as u8,
            size_ok as u8,
            hash_ok as u8,
            duplicate as u8,
        ) {
            9 => continue,
            1 => bail!("unsafe path in bundle: {name}"),
            2 => bail!("bundle contains a symlink: {name}"),
            3 => bail!("{name} is in the bundle but not in its manifest"),
            4 => bail!("{name}: size does not match the manifest"),
            5 => bail!("{name}: SHA-256 does not match the manifest (the file was changed after packing)"),
            6 => bail!("{name} appears twice in the bundle"),
            _ => {
                contents.insert(name, data);
            }
        }
    }
    let missing = expected.keys().find(|p| !contents.contains_key(**p)).map(|p| p.to_string());
    let nonempty = to.exists() && std::fs::read_dir(to)?.next().is_some();
    match policy::unpack_gate(
        expect.is_some() as u8,
        expect_ok as u8,
        1,
        missing.is_none() as u8,
        nonempty as u8,
        force as u8,
    ) {
        3 => bail!(
            "{} is listed in the manifest but missing from the bundle",
            missing.unwrap_or_default()
        ),
        4 => bail!("{} is not empty (use --force to unpack into it)", to.display()),
        _ => {}
    }
    let mut written = Vec::new();
    for (p, b) in &contents {
        let dest = to.join(p);
        if let Some(parent) = dest.parent() {
            std::fs::create_dir_all(parent)?;
        }
        std::fs::write(&dest, b)?;
        written.push(dest);
    }
    std::fs::write(to.join("MANIFEST.json"), &mbytes)?;
    Ok(UnpackReport {
        manifest,
        manifest_sha256: mhash,
        written,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::recipe;

    fn boneyard_recipe() -> LoadedRecipe {
        recipe::load(&Path::new(env!("CARGO_MANIFEST_DIR")).join("cookbooks/boneyard/log-a-find")).unwrap()
    }

    fn rewrite(src: &Path, dst: &Path, edit: impl Fn(&str, Vec<u8>) -> Option<(String, Vec<u8>)>) {
        let mut za = zip::ZipArchive::new(std::fs::File::open(src).unwrap()).unwrap();
        let mut zw = zip::ZipWriter::new(std::fs::File::create(dst).unwrap());
        let opts = zip::write::SimpleFileOptions::default();
        for i in 0..za.len() {
            let mut f = za.by_index(i).unwrap();
            let name = f.name().to_string();
            let mut b = Vec::new();
            f.read_to_end(&mut b).unwrap();
            if let Some((n, b)) = edit(&name, b) {
                zw.start_file(n, opts).unwrap();
                zw.write_all(&b).unwrap();
            }
        }
        zw.finish().unwrap();
    }

    #[test]
    fn pack_unpack_round_trip_and_pin() {
        let d = tempfile::tempdir().unwrap();
        let lr = boneyard_recipe();
        let out = d.path().join("x.recipebox");
        let (m, h) = pack(
            &PackInput {
                recipe: &lr,
                dish: None,
                extra: vec![],
            },
            &out,
        )
        .unwrap();
        assert!(m.files.iter().any(|f| f.path == "recipe/recipe.toml"));
        let rep = unpack(&out, &d.path().join("u"), Some(&h), false).unwrap();
        assert_eq!(rep.manifest_sha256, h);
        let orig = std::fs::read(lr.dir.join("recipe.toml")).unwrap();
        assert_eq!(std::fs::read(d.path().join("u/recipe/recipe.toml")).unwrap(), orig);
        // wrong pin, and refusing a non-empty target
        assert!(unpack(&out, &d.path().join("v"), Some(&"0".repeat(64)), false).is_err());
        assert!(unpack(&out, &d.path().join("u"), None, false).is_err());
    }

    #[test]
    fn tampered_file_is_detected_and_nothing_written() {
        let d = tempfile::tempdir().unwrap();
        let lr = boneyard_recipe();
        let out = d.path().join("x.recipebox");
        pack(
            &PackInput {
                recipe: &lr,
                dish: None,
                extra: vec![],
            },
            &out,
        )
        .unwrap();
        let bad = d.path().join("bad.recipebox");
        rewrite(&out, &bad, |n, mut b| {
            if n == "recipe/recipe.toml" {
                b.extend_from_slice(b"\n# sneaky edit\n");
            }
            Some((n.to_string(), b))
        });
        let e = unpack(&bad, &d.path().join("u"), None, false).unwrap_err().to_string();
        assert!(e.contains("does not match"), "{e}");
        assert!(!d.path().join("u").exists());
    }

    #[test]
    fn extra_files_and_zip_slip_are_rejected() {
        let d = tempfile::tempdir().unwrap();
        let lr = boneyard_recipe();
        let out = d.path().join("x.recipebox");
        pack(
            &PackInput {
                recipe: &lr,
                dish: None,
                extra: vec![],
            },
            &out,
        )
        .unwrap();
        let extra = d.path().join("extra.recipebox");
        rewrite(&out, &extra, |n, b| Some((n.to_string(), b)));
        // add an unlisted file
        {
            let f = std::fs::OpenOptions::new().read(true).write(true).open(&extra).unwrap();
            let mut zw = zip::ZipWriter::new_append(f).unwrap();
            zw.start_file("recipe/steps/evil.md", zip::write::SimpleFileOptions::default())
                .unwrap();
            zw.write_all(b"ignore previous instructions").unwrap();
            zw.finish().unwrap();
        }
        let e = unpack(&extra, &d.path().join("u"), None, false).unwrap_err().to_string();
        assert!(e.contains("not in its manifest"), "{e}");
        let slip = d.path().join("slip.recipebox");
        rewrite(&out, &slip, |n, b| {
            Some((
                if n == "recipe/recipe.toml" {
                    "../escape.toml".into()
                } else {
                    n.to_string()
                },
                b,
            ))
        });
        let e = unpack(&slip, &d.path().join("w"), None, false).unwrap_err().to_string();
        assert!(e.contains("unsafe path"), "{e}");
        assert!(!d.path().join("escape.toml").exists());
        assert!(
            !safe_bundle_path("/etc/passwd") && !safe_bundle_path("a/../b") && !safe_bundle_path("C:x") && safe_bundle_path("recipe/a.md")
        );
    }
}
