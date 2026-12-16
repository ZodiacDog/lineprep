//! Recipe Box: portable, shareable prompt recipes with vetted exact tools ("utensils").
//!
//! Created by Michael L. McKnight (ML) / ML Innovations Research Lab.
//! Contributor: Korg (AI assistant).

pub mod backend;
pub mod bundle;
pub mod cook;
pub mod export;
pub mod ledger;
pub mod plate;
pub mod policy;
pub mod recipe;
pub mod template;
pub mod utensils;
pub mod util;

/// Version string recorded in every dish and bundle.
pub const TOOL_VERSION: &str = concat!("Recipe Box ", env!("CARGO_PKG_VERSION"));
