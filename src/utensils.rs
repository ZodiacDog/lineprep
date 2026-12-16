//! The fixed, vetted set of built-in utensils.
//!
//! A recipe can only call utensils listed in [CATALOG]. There is deliberately no utensil that
//! runs scripts, shells, or code supplied by a recipe.

use crate::ledger;
use crate::util::{round_to, sha256_file};
use anyhow::{anyhow, bail, Context, Result};
use serde_json::{json, Map, Value};
use std::collections::BTreeMap;
use std::path::Path;

pub struct Arg {
    pub name: &'static str,
    pub required: bool,
    pub help: &'static str,
}

pub struct UtensilSpec {
    pub name: &'static str,
    pub summary: &'static str,
    pub args: &'static [Arg],
}

const fn a(name: &'static str, required: bool, help: &'static str) -> Arg {
    Arg { name, required, help }
}

pub const CATALOG: &[UtensilSpec] = &[
    UtensilSpec {
        name: "hash.sha256",
        summary: "SHA-256 fingerprint of a file.",
        args: &[a("path", true, "file to hash")],
    },
    UtensilSpec {
        name: "exif.read",
        summary: "Camera, capture time and GPS position (decimal degrees) from a photo's EXIF data.",
        args: &[a("path", true, "photo file (JPEG, TIFF, HEIF, PNG, WebP)")],
    },
    UtensilSpec {
        name: "findlog.append",
        summary: "Append a find to a tamper-evident SHA-256 hash-chained ledger (JSON Lines). Refuses to append to a broken ledger.",
        args: &[
            a("ledger", true, "ledger file (created if missing)"),
            a("find_id", true, "field id of the find"),
            a("description", true, "what was found"),
            a("depth_m", false, "depth in metres"),
            a("layer", false, "layer or context"),
            a("lat", false, "latitude, decimal degrees"),
            a("lon", false, "longitude, decimal degrees"),
            a("photo", false, "photo file; its SHA-256 is recorded"),
            a("finder", false, "who found it"),
            a("notes", false, "free notes"),
            a("recorded_at", false, "timestamp override (RFC 3339); default now (UTC)"),
        ],
    },
    UtensilSpec {
        name: "findlog.verify",
        summary: "Re-check every link of a find ledger: edits, deletions, insertions, reordering, and photos changed since logging.",
        args: &[
            a("ledger", true, "ledger file"),
            a("photos_root", false, "folder that relative photo paths are resolved against"),
        ],
    },
    UtensilSpec {
        name: "units.length",
        summary: "Exact length conversion between mm, cm, m, km, in, ft, yd.",
        args: &[a("value", true, "number"), a("from", true, "unit"), a("to", true, "unit")],
    },
    UtensilSpec {
        name: "photogrammetry.plan",
        summary: "Field of view, footprint, ground sample distance and photos per ring for a target overlap.",
        args: &[
            a("sensor_width_mm", true, "camera sensor width, mm"),
            a("focal_length_mm", true, "lens focal length, mm"),
            a("image_width_px", true, "image width, pixels"),
            a("distance_mm", true, "camera-to-object distance, mm"),
            a("object_length_mm", true, "longest dimension of the object, mm"),
            a("overlap", false, "fraction shared by neighbouring photos, 0.5-0.95 (default 0.7)"),
            a("rings", false, "number of camera rings at different heights (default 3)"),
            a("top_views", false, "extra photos from above (default 4)"),
        ],
    },
    UtensilSpec {
        name: "sampling.intervals",
        summary: "Contiguous sample-interval table (ids with top/bottom depths) for a sediment section.",
        args: &[
            a("top_cm", true, "top of the section, cm"),
            a("bottom_cm", true, "bottom of the section, cm"),
            a("interval_cm", true, "sample thickness, cm"),
            a("prefix", false, "sample id prefix (default S)"),
        ],
    },
    UtensilSpec {
        name: "logger.capacity",
        summary: "How long a data logger runs before its memory fills.",
        args: &[
            a("memory_readings", true, "total readings the logger can store"),
            a("channels", true, "readings taken per interval (sensors)"),
            a("interval_minutes", true, "minutes between readings"),
        ],
    },
];

/// Look up a utensil by name.
pub fn spec(name: &str) -> Option<&'static UtensilSpec> {
    CATALOG.iter().find(|u| u.name == name)
}

fn num(args: &BTreeMap<String, String>, k: &str) -> Result<f64> {
    let s = args.get(k).ok_or_else(|| anyhow!("missing argument '{k}'"))?;
    let v: f64 = s.trim().parse().map_err(|_| anyhow!("argument '{k}' = '{s}' is not a number"))?;
    if !v.is_finite() {
        bail!("argument '{k}' must be finite");
    }
    Ok(v)
}

fn num_or(args: &BTreeMap<String, String>, k: &str, d: f64) -> Result<f64> {
    if args.contains_key(k) {
        num(args, k)
    } else {
        Ok(d)
    }
}

fn text<'a>(args: &'a BTreeMap<String, String>, k: &str) -> Result<&'a str> {
    args.get(k).map(String::as_str).ok_or_else(|| anyhow!("missing argument '{k}'"))
}

/// Run a utensil. Empty-string arguments are treated as absent.
pub fn run(name: &str, raw: &BTreeMap<String, String>) -> Result<Value> {
    let sp = spec(name).ok_or_else(|| anyhow!("unknown utensil '{name}'"))?;
    let args: BTreeMap<String, String> = raw
        .iter()
        .filter(|(_, v)| !v.trim().is_empty())
        .map(|(k, v)| (k.clone(), v.clone()))
        .collect();
    for ar in sp.args {
        if ar.required && !args.contains_key(ar.name) {
            bail!("utensil '{name}' needs argument '{}'", ar.name);
        }
    }
    match name {
        "hash.sha256" => {
            let p = text(&args, "path")?;
            let (h, n) = sha256_file(Path::new(p))?;
            Ok(json!({"path": p, "sha256": h, "bytes": n}))
        }
        "exif.read" => exif_read(Path::new(text(&args, "path")?)),
        "findlog.append" => {
            let mut payload = Map::new();
            for k in ["find_id", "description", "layer", "finder", "notes"] {
                if let Some(v) = args.get(k) {
                    payload.insert(k.into(), json!(v.trim()));
                }
            }
            for k in ["depth_m", "lat", "lon"] {
                if args.contains_key(k) {
                    payload.insert(k.into(), json!(num(&args, k)?));
                }
            }
            if let Some(lat) = payload.get("lat").and_then(Value::as_f64) {
                if !(-90.0..=90.0).contains(&lat) {
                    bail!("lat {lat} is out of range");
                }
            }
            if let Some(lon) = payload.get("lon").and_then(Value::as_f64) {
                if !(-180.0..=180.0).contains(&lon) {
                    bail!("lon {lon} is out of range");
                }
            }
            if payload.contains_key("lat") != payload.contains_key("lon") {
                bail!("give both lat and lon, or neither");
            }
            if payload.contains_key("lat") {
                payload.insert("gps_source".into(), json!("entered by hand"));
            }
            if let Some(p) = args.get("photo") {
                let (h, n) = sha256_file(Path::new(p))?;
                payload.insert("photo".into(), json!(p));
                payload.insert("photo_sha256".into(), json!(h));
                payload.insert("photo_bytes".into(), json!(n));
                let ex = exif_read(Path::new(p))?;
                if let Some(t) = ex["datetime_original"].as_str() {
                    payload.insert("photo_taken".into(), json!(t));
                }
                if !payload.contains_key("lat") {
                    if let (Some(la), Some(lo)) = (ex["gps"]["lat"].as_f64(), ex["gps"]["lon"].as_f64()) {
                        payload.insert("lat".into(), json!(la));
                        payload.insert("lon".into(), json!(lo));
                        payload.insert("gps_source".into(), json!("photo EXIF"));
                    }
                }
            }
            let entry = ledger::append(
                Path::new(text(&args, "ledger")?),
                Value::Object(payload),
                args.get("recorded_at").map(String::as_str),
            )?;
            Ok(json!({"ledger": text(&args, "ledger")?, "entry": entry, "head": entry["hash"], "seq": entry["seq"]}))
        }
        "findlog.verify" => {
            let rep = ledger::verify(Path::new(text(&args, "ledger")?), args.get("photos_root").map(Path::new))?;
            Ok(serde_json::to_value(rep)?)
        }
        "units.length" => {
            let v = num(&args, "value")?;
            let from = text(&args, "from")?;
            let to = text(&args, "to")?;
            let r = convert_length(v, from, to)?;
            Ok(json!({"value": v, "from": from, "to": to, "result": r}))
        }
        "photogrammetry.plan" => photogrammetry_plan(&args),
        "sampling.intervals" => sampling_intervals(&args),
        "logger.capacity" => {
            let mem = num(&args, "memory_readings")?;
            let ch = num(&args, "channels")?;
            let iv = num(&args, "interval_minutes")?;
            if mem <= 0.0 || ch < 1.0 || iv <= 0.0 {
                bail!("memory_readings and interval_minutes must be > 0 and channels >= 1");
            }
            let per_day = ch * 1440.0 / iv;
            let days = mem / per_day;
            Ok(
                json!({"readings_per_day": round_to(per_day, 3), "days": round_to(days, 2), "whole_days": days.floor(), "years": round_to(days / 365.25, 3)}),
            )
        }
        _ => bail!("utensil '{name}' is declared but not implemented"),
    }
}

/// Metres per unit (exact by definition: 1 in = 0.0254 m).
pub fn metres_per(unit: &str) -> Result<f64> {
    Ok(match unit.trim().to_ascii_lowercase().as_str() {
        "mm" => 0.001,
        "cm" => 0.01,
        "m" => 1.0,
        "km" => 1000.0,
        "in" => 0.0254,
        "ft" => 0.3048,
        "yd" => 0.9144,
        other => bail!("unknown length unit '{other}' (use mm, cm, m, km, in, ft, yd)"),
    })
}

pub fn convert_length(v: f64, from: &str, to: &str) -> Result<f64> {
    Ok(round_to(v * metres_per(from)? / metres_per(to)?, 9))
}

fn photogrammetry_plan(args: &BTreeMap<String, String>) -> Result<Value> {
    let sw = num(args, "sensor_width_mm")?;
    let f = num(args, "focal_length_mm")?;
    let px = num(args, "image_width_px")?;
    let d = num(args, "distance_mm")?;
    let len = num(args, "object_length_mm")?;
    let overlap = num_or(args, "overlap", 0.7)?;
    let rings = num_or(args, "rings", 3.0)?;
    let top = num_or(args, "top_views", 4.0)?;
    if sw <= 0.0 || f <= 0.0 || px < 1.0 || d <= 0.0 || len <= 0.0 {
        bail!("sizes and distances must be positive");
    }
    if !(0.5..=0.95).contains(&overlap) {
        bail!("overlap must be between 0.5 and 0.95");
    }
    if !(1.0..=10.0).contains(&rings) || !(0.0..=50.0).contains(&top) {
        bail!("rings must be 1-10 and top_views 0-50");
    }
    let hfov = 2.0 * (sw / (2.0 * f)).atan();
    let hfov_deg = hfov.to_degrees();
    let footprint = sw * d / f; // width of the scene covered at distance d
    let gsd = footprint / px; // mm per pixel
    let step_deg = hfov_deg * (1.0 - overlap);
    let per_ring = (360.0 / step_deg).ceil();
    let fill = len / footprint;
    let sections = if fill > 0.8 { (fill / 0.8).ceil() } else { 1.0 };
    let total = (per_ring * rings.round() + top.round()) * sections;
    Ok(json!({
        "horizontal_fov_deg": round_to(hfov_deg, 3),
        "footprint_width_mm": round_to(footprint, 1),
        "ground_sample_distance_mm_per_px": round_to(gsd, 4),
        "angular_step_deg": round_to(step_deg, 3),
        "photos_per_ring": per_ring,
        "rings": rings.round(),
        "top_views": top.round(),
        "object_fills_frame_fraction": round_to(fill, 3),
        "sections_needed": sections,
        "total_photos": total,
        "note": if sections > 1.0 { "Object is wider than about 80% of the frame at this distance: capture it in overlapping sections, or step back (coarser detail)." } else { "Object fits in the frame at this distance." },
    }))
}

fn sampling_intervals(args: &BTreeMap<String, String>) -> Result<Value> {
    let top = num(args, "top_cm")?;
    let bottom = num(args, "bottom_cm")?;
    let step = num(args, "interval_cm")?;
    let prefix = args.get("prefix").map(String::as_str).unwrap_or("S");
    if bottom <= top {
        bail!("bottom_cm must be deeper (larger) than top_cm");
    }
    if step <= 0.0 {
        bail!("interval_cm must be > 0");
    }
    let n = ((bottom - top) / step - 1e-9).ceil() as usize;
    if n > 2000 {
        bail!("{n} samples is too many for one plan (max 2000)");
    }
    let width = n.to_string().len().max(3);
    let mut rows = Vec::with_capacity(n);
    for i in 0..n {
        let t = round_to(top + step * i as f64, 4);
        let b = round_to((top + step * (i + 1) as f64).min(bottom), 4);
        rows.push(json!({"id": format!("{prefix}-{:0width$}", i + 1, width = width), "top_cm": t, "bottom_cm": b}));
    }
    Ok(json!({"count": n, "top_cm": top, "bottom_cm": bottom, "interval_cm": step, "samples": rows}))
}

fn rational_triplet_to_deg(f: &exif::Field) -> Option<f64> {
    if let exif::Value::Rational(v) = &f.value {
        if v.len() >= 3 && v.iter().all(|r| r.denom != 0) {
            return Some(v[0].to_f64() + v[1].to_f64() / 60.0 + v[2].to_f64() / 3600.0);
        }
    }
    None
}

fn ascii_first(f: &exif::Field) -> Option<String> {
    if let exif::Value::Ascii(v) = &f.value {
        return v.first().map(|b| String::from_utf8_lossy(b).trim().to_string());
    }
    None
}

/// Read camera, timestamp and GPS from a photo. A photo with no EXIF is not an error.
pub fn exif_read(path: &Path) -> Result<Value> {
    let (sha, bytes) = sha256_file(path)?;
    let file = std::fs::File::open(path).with_context(|| format!("cannot open {}", path.display()))?;
    let mut rdr = std::io::BufReader::new(file);
    let ex = match exif::Reader::new().read_from_container(&mut rdr) {
        Ok(e) => e,
        Err(exif::Error::NotFound(_)) => {
            return Ok(json!({"path": path.display().to_string(), "sha256": sha, "bytes": bytes, "has_exif": false, "gps": null}));
        }
        Err(e) => bail!("cannot read EXIF from {}: {e}", path.display()),
    };
    let get = |t: exif::Tag| ex.get_field(t, exif::In::PRIMARY);
    let s = |t: exif::Tag| get(t).and_then(ascii_first);
    let lat = get(exif::Tag::GPSLatitude).and_then(rational_triplet_to_deg);
    let lon = get(exif::Tag::GPSLongitude).and_then(rational_triplet_to_deg);
    let gps = match (lat, lon) {
        (Some(la), Some(lo)) => {
            let la = if s(exif::Tag::GPSLatitudeRef).as_deref() == Some("S") {
                -la
            } else {
                la
            };
            let lo = if s(exif::Tag::GPSLongitudeRef).as_deref() == Some("W") {
                -lo
            } else {
                lo
            };
            let alt = get(exif::Tag::GPSAltitude).and_then(|f| match &f.value {
                exif::Value::Rational(v) if !v.is_empty() && v[0].denom != 0 => Some(v[0].to_f64()),
                _ => None,
            });
            let below = get(exif::Tag::GPSAltitudeRef).and_then(|f| f.value.get_uint(0)) == Some(1);
            let alt = alt.map(|a| if below { -a } else { a });
            json!({"lat": round_to(la, 7), "lon": round_to(lo, 7), "alt_m": alt.map(|a| round_to(a, 2))})
        }
        _ => Value::Null,
    };
    Ok(json!({
        "path": path.display().to_string(),
        "sha256": sha,
        "bytes": bytes,
        "has_exif": true,
        "make": s(exif::Tag::Make),
        "model": s(exif::Tag::Model),
        "datetime_original": s(exif::Tag::DateTimeOriginal),
        "gps": gps,
    }))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn args(kv: &[(&str, &str)]) -> BTreeMap<String, String> {
        kv.iter().map(|(k, v)| (k.to_string(), v.to_string())).collect()
    }

    #[test]
    fn length_conversion_is_exact() {
        assert_eq!(convert_length(10.0, "ft", "m").unwrap(), 3.048);
        assert_eq!(convert_length(1.0, "in", "mm").unwrap(), 25.4);
        assert_eq!(convert_length(65.0, "ft", "m").unwrap(), 19.812);
        assert!(convert_length(1.0, "furlong", "m").is_err());
    }

    #[test]
    fn photogrammetry_plan_math() {
        // 36 mm full frame, 50 mm lens, 6000 px wide, 1 m away, 300 mm bone, 70% overlap
        let v = run(
            "photogrammetry.plan",
            &args(&[
                ("sensor_width_mm", "36"),
                ("focal_length_mm", "50"),
                ("image_width_px", "6000"),
                ("distance_mm", "1000"),
                ("object_length_mm", "300"),
            ]),
        )
        .unwrap();
        assert_eq!(v["footprint_width_mm"], 720.0);
        assert_eq!(v["ground_sample_distance_mm_per_px"], 0.12);
        assert_eq!(v["horizontal_fov_deg"], 39.598); // 2*atan(0.36)
        assert_eq!(v["photos_per_ring"], 31.0); // ceil(360 / 11.879)
        assert_eq!(v["total_photos"], 97.0); // 31*3 + 4
        assert_eq!(v["sections_needed"], 1.0);
        // a 10-foot (3048 mm) tusk at the same distance needs sections
        let t = run(
            "photogrammetry.plan",
            &args(&[
                ("sensor_width_mm", "36"),
                ("focal_length_mm", "50"),
                ("image_width_px", "6000"),
                ("distance_mm", "1000"),
                ("object_length_mm", "3048"),
            ]),
        )
        .unwrap();
        assert_eq!(t["sections_needed"], 6.0); // 3048/720 = 4.233 -> /0.8 -> 5.29 -> 6
    }

    #[test]
    fn sampling_table_is_contiguous_and_truncated() {
        let v = run(
            "sampling.intervals",
            &args(&[("top_cm", "100"), ("bottom_cm", "111"), ("interval_cm", "2"), ("prefix", "YD")]),
        )
        .unwrap();
        assert_eq!(v["count"], 6);
        let s = v["samples"].as_array().unwrap();
        assert_eq!(s[0]["id"], "YD-001");
        assert_eq!(s[0]["top_cm"], 100.0);
        assert_eq!(s[5]["bottom_cm"], 111.0); // last interval truncated to the bottom
        for w in s.windows(2) {
            assert_eq!(w[0]["bottom_cm"], w[1]["top_cm"]);
        }
        assert!(run(
            "sampling.intervals",
            &args(&[("top_cm", "5"), ("bottom_cm", "1"), ("interval_cm", "1")])
        )
        .is_err());
    }

    #[test]
    fn logger_capacity_math() {
        // 4 channels every 15 min = 384/day; 64,000 readings -> 166.67 days
        let v = run(
            "logger.capacity",
            &args(&[("memory_readings", "64000"), ("channels", "4"), ("interval_minutes", "15")]),
        )
        .unwrap();
        assert_eq!(v["readings_per_day"], 384.0);
        assert_eq!(v["days"], 166.67);
        assert_eq!(v["whole_days"], 166.0);
    }

    #[test]
    fn missing_required_and_unknown_utensil() {
        assert!(run("units.length", &args(&[("value", "1"), ("from", "m")])).is_err());
        assert!(run("shell.run", &args(&[])).is_err());
        // empty string counts as missing
        assert!(run("units.length", &args(&[("value", ""), ("from", "m"), ("to", "ft")])).is_err());
    }

    #[test]
    fn exif_gps_from_sample_photo() {
        let p = Path::new(env!("CARGO_MANIFEST_DIR")).join("samples/photos/find-001-tusk.jpg");
        let v = exif_read(&p).unwrap();
        assert_eq!(v["has_exif"], true);
        assert_eq!(v["make"], "SampleCam");
        assert_eq!(v["datetime_original"], "2026:06:14 10:32:05");
        assert_eq!(v["gps"]["lat"], 64.84);
        assert_eq!(v["gps"]["lon"], -147.72);
        assert_eq!(v["gps"]["alt_m"], 150.0);
        let q = Path::new(env!("CARGO_MANIFEST_DIR")).join("samples/photos/find-002-bone.jpg");
        assert_eq!(exif_read(&q).unwrap()["gps"], Value::Null);
    }
}
