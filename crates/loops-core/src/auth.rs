//! Saved provider keys, and the one way loops writes a file it must not tear.
//!
//! ```text
//!  ~/.loops/auth.json   {"anthropic": "sk-ant-…"}
//! ```
//!
//! The file is a flat map from provider name to API key. A key in the
//! environment ([`ENV_KEY`]) always wins over the file. On Unix the file is
//! created readable by its owner only (mode `0600`); on Windows it inherits
//! the user profile's permissions. Nothing here ever prints a key: errors and
//! notices name the file, never what is in it.

use std::{
    collections::BTreeMap,
    fmt,
    fs::{self, OpenOptions},
    io::{self, Write},
    path::{Path, PathBuf},
};

/// The environment variable that holds an Anthropic API key.
pub const ENV_KEY: &str = "ANTHROPIC_API_KEY";

/// The provider name Anthropic's key is saved under.
pub const ANTHROPIC: &str = "anthropic";

/// Whether [`ENV_KEY`] holds a key (set and not blank).
pub fn env_key_set() -> bool {
    env_key().is_some()
}

/// The key in [`ENV_KEY`], trimmed, if it holds one.
pub fn env_key() -> Option<String> {
    let key = std::env::var(ENV_KEY).ok()?;
    let key = key.trim();
    (!key.is_empty()).then(|| key.to_owned())
}

/// The keys saved in a file (see the module docs), as loaded or as edited
/// since. Changes reach the file only through [`Credentials::save`].
#[derive(Clone, Default, PartialEq, Eq)]
pub struct Credentials {
    /// Where the keys live; `None` when there is no home directory.
    path: Option<PathBuf>,
    keys: BTreeMap<String, String>,
}

/// Lists the providers that have a key, never the keys.
impl fmt::Debug for Credentials {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("Credentials")
            .field("path", &self.path)
            .field("providers", &self.keys.keys().collect::<Vec<_>>())
            .finish()
    }
}

impl Credentials {
    /// `~/.loops/auth.json`, or `None` when there is no home directory.
    pub fn path() -> Option<PathBuf> {
        Some(std::env::home_dir()?.join(".loops").join("auth.json"))
    }

    /// The saved keys; none when the file is absent, unreadable or malformed.
    pub fn load() -> Credentials {
        Credentials::load_report().0
    }

    /// [`Credentials::load`], plus a notice for the user when the file exists
    /// but could not be used. Show it once.
    pub fn load_report() -> (Credentials, Option<String>) {
        match Credentials::path() {
            Some(path) => Credentials::load_from(path),
            None => (Credentials::default(), None),
        }
    }

    /// The keys saved at `path`, plus a notice when it exists but could not
    /// be used. They are saved back to `path`.
    pub fn load_from(path: PathBuf) -> (Credentials, Option<String>) {
        let (keys, notice) = match fs::read_to_string(&path) {
            Ok(text) => match serde_json::from_str::<BTreeMap<String, String>>(&text) {
                Ok(keys) => (keys, None),
                // The parse error is left out: serde can quote the values, and
                // they are keys.
                Err(err) => (
                    BTreeMap::new(),
                    Some(format!(
                        "{} is malformed (line {}, column {}); ignoring saved keys until /login replaces it",
                        path.display(),
                        err.line(),
                        err.column()
                    )),
                ),
            },
            Err(err) if err.kind() == io::ErrorKind::NotFound => (BTreeMap::new(), None),
            Err(err) => (
                BTreeMap::new(),
                Some(format!(
                    "could not read {}: {err}; ignoring saved keys",
                    path.display()
                )),
            ),
        };
        let credentials = Credentials {
            path: Some(path),
            keys,
        };
        (credentials, notice)
    }

    /// Where these keys are saved, if anywhere.
    pub fn file(&self) -> Option<&Path> {
        self.path.as_deref()
    }

    /// The key saved for `provider` (e.g. [`ANTHROPIC`]), if any.
    pub fn get(&self, provider: &str) -> Option<&str> {
        self.keys.get(provider).map(String::as_str)
    }

    /// Sets the key for `provider`, replacing any.
    pub fn set(&mut self, provider: &str, key: impl Into<String>) {
        self.keys.insert(provider.to_owned(), key.into());
    }

    /// Forgets the key for `provider`; true if there was one.
    pub fn remove(&mut self, provider: &str) -> bool {
        self.keys.remove(provider).is_some()
    }

    /// Writes the keys to the file (see [`write_atomic`]), or deletes the file
    /// when none are left. Fails when there is nowhere to save.
    pub fn save(&self) -> io::Result<()> {
        let Some(path) = &self.path else {
            return Err(io::Error::new(
                io::ErrorKind::NotFound,
                "no home directory to save keys in",
            ));
        };
        if self.keys.is_empty() {
            return match fs::remove_file(path) {
                Err(err) if err.kind() != io::ErrorKind::NotFound => Err(err),
                _ => Ok(()),
            };
        }
        let json = serde_json::to_vec_pretty(&self.keys)?;
        write_atomic(path, &json)
    }
}

/// Writes `bytes` to `path` so that a crash never leaves half a file: they go
/// to `<path>.tmp` first, which is then renamed over `path`. Missing parent
/// directories are created. On Unix the temporary file is created with mode
/// `0600`, so the content is never readable by others, not even briefly.
pub fn write_atomic(path: &Path, bytes: &[u8]) -> io::Result<()> {
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent)?;
    }
    let mut name = path
        .file_name()
        .ok_or_else(|| io::Error::new(io::ErrorKind::InvalidInput, "not a file path"))?
        .to_os_string();
    name.push(".tmp");
    let tmp = path.with_file_name(name);
    // A leftover from a crash would make `create_new` fail.
    let _ = fs::remove_file(&tmp);

    let mut options = OpenOptions::new();
    options.write(true).create_new(true);
    #[cfg(unix)]
    std::os::unix::fs::OpenOptionsExt::mode(&mut options, 0o600);
    let written = options
        .open(&tmp)
        .and_then(|mut file| file.write_all(bytes))
        .and_then(|()| fs::rename(&tmp, path));
    if written.is_err() {
        let _ = fs::remove_file(&tmp);
    }
    written
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::test_support::TempDir;

    #[test]
    fn keys_round_trip_through_the_file() {
        let dir = TempDir::new("auth-roundtrip");
        let path = dir.0.join("nested/auth.json");
        let (mut credentials, notice) = Credentials::load_from(path.clone());
        assert_eq!(notice, None, "an absent file is not a problem");
        assert_eq!(credentials.get(ANTHROPIC), None);

        credentials.set(ANTHROPIC, "sk-ant-one");
        credentials.save().unwrap();
        credentials.set(ANTHROPIC, "sk-ant-two");
        credentials.set("openai", "sk-other");
        credentials.save().unwrap();
        assert!(!dir.0.join("nested/auth.json.tmp").exists());

        let (loaded, notice) = Credentials::load_from(path.clone());
        assert_eq!(notice, None);
        assert_eq!(loaded, credentials);
        assert_eq!(loaded.get(ANTHROPIC), Some("sk-ant-two"));
        assert_eq!(loaded.file(), Some(path.as_path()));
        let on_disk: BTreeMap<String, String> =
            serde_json::from_str(&dir.read("nested/auth.json")).unwrap();
        assert_eq!(on_disk.len(), 2);
    }

    #[test]
    fn removing_the_last_key_deletes_the_file() {
        let dir = TempDir::new("auth-remove");
        let path = dir.0.join("auth.json");
        let (mut credentials, _) = Credentials::load_from(path.clone());
        credentials.set(ANTHROPIC, "sk-ant-one");
        credentials.set("openai", "sk-other");
        credentials.save().unwrap();

        assert!(credentials.remove(ANTHROPIC));
        assert!(!credentials.remove(ANTHROPIC), "already gone");
        credentials.save().unwrap();
        let (loaded, _) = Credentials::load_from(path.clone());
        assert_eq!(loaded.get(ANTHROPIC), None);
        assert_eq!(loaded.get("openai"), Some("sk-other"));

        credentials.remove("openai");
        credentials.save().unwrap();
        assert!(!path.exists());
        credentials.save().unwrap();
    }

    #[test]
    fn a_malformed_file_loads_empty_with_a_notice_and_can_still_be_removed() {
        let dir = TempDir::new("auth-malformed");
        let path = dir.0.join("auth.json");
        for text in [r#"{"anthropic": "sk-ant-secret""#, r#"["sk-ant-secret"]"#] {
            dir.write("auth.json", text);
            let (mut credentials, notice) = Credentials::load_from(path.clone());
            assert_eq!(credentials.get(ANTHROPIC), None);
            let notice = notice.expect("a notice");
            assert!(notice.contains("auth.json is malformed"), "{notice}");
            assert!(!notice.contains("sk-ant-secret"), "{notice}");

            credentials.remove(ANTHROPIC);
            credentials.save().unwrap();
            assert!(!path.exists(), "{text}");
        }
    }

    #[test]
    fn debug_names_providers_but_not_keys() {
        let dir = TempDir::new("auth-debug");
        let (mut credentials, _) = Credentials::load_from(dir.0.join("auth.json"));
        credentials.set(ANTHROPIC, "sk-ant-secret");
        let shown = format!("{credentials:?}");
        assert!(shown.contains("anthropic"), "{shown}");
        assert!(!shown.contains("sk-ant-secret"), "{shown}");
    }

    #[test]
    fn write_atomic_replaces_the_file_and_leaves_no_temporary() {
        let dir = TempDir::new("auth-write-atomic");
        let path = dir.0.join("a/b/file.json");
        write_atomic(&path, b"one").unwrap();
        // A temporary left by a crash does not get in the way.
        dir.write("a/b/file.json.tmp", "stale");
        write_atomic(&path, b"two").unwrap();
        assert_eq!(dir.read("a/b/file.json"), "two");
        assert!(!dir.0.join("a/b/file.json.tmp").exists());
    }

    #[cfg(unix)]
    #[test]
    fn written_files_are_private_to_their_owner() {
        use std::os::unix::fs::PermissionsExt;

        let dir = TempDir::new("auth-mode");
        let path = dir.0.join("auth.json");
        let (mut credentials, _) = Credentials::load_from(path.clone());
        credentials.set(ANTHROPIC, "sk-ant-one");
        credentials.save().unwrap();
        let mode = fs::metadata(&path).unwrap().permissions().mode();
        assert_eq!(mode & 0o777, 0o600, "{mode:o}");
    }
}
