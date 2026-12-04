//! Tools the model can call, and the six the harness ships.
//!
//! A [`Tool`] describes itself with a [`ToolSpec`] (name, description, JSON
//! schema of its arguments) and runs on the raw JSON arguments string the model
//! produced, handing back a [`ToolOutput`]: text, and for a tool that looks at
//! something, a picture. A [`ToolSet`] is the list handed to the agent loop.
//! The tools that drive a browser are in [`crate::browser`].
//!
//! Three shipped tools only read (`read_file`, `list_files`, `grep`); two change files
//! (`edit_file`, `write_file`); one runs shell commands (`bash`). A tool that
//! changes things says so with [`Tool::mutates`] and describes the change
//! before making it with [`Tool::preview`], so the agent can show the user
//! exactly what would happen and run it only after a yes.
//!
//! Every shipped tool works inside one root directory (the directory the
//! harness started in). The file tools refuse paths that resolve outside it.
//! `bash` starts its commands there but cannot be confined: a shell can `cd`
//! anywhere. That is why each command is shown and approved on its own, and
//! why "don't ask again" for it is keyed by the exact command
//! ([`Tool::permission_scope`]), not by the tool.

use std::{
    path::{Component, Path, PathBuf},
    process::Stdio,
    sync::Arc,
    time::Duration,
};

use anyhow::{Context, Result, anyhow, bail};
use serde::{Deserialize, de::DeserializeOwned};
use serde_json::{Value, json};
use tokio::io::{AsyncRead, AsyncReadExt};

use crate::{Image, backend::BoxFuture};

/// Most file lines `read_file` returns.
const READ_MAX_LINES: usize = 400;
/// Most bytes `read_file` returns (line-number prefixes included).
const READ_MAX_BYTES: usize = 64 * 1024;
/// Starts the line `read_file` appends when it cuts a file short.
const TRUNCATED: &str = "[truncated:";
/// Directory entries `list_files` leaves out: big, and noise to the model.
const LIST_SKIP: [&str; 2] = [".git", "target"];
/// Directory names `grep` does not go into when git cannot say what to skip.
const GREP_SKIP: [&str; 3] = [".git", "target", "node_modules"];
/// Most matching lines `grep` returns.
const GREP_MAX_MATCHES: usize = 200;
/// Most characters of one line `grep` shows.
const GREP_MAX_LINE: usize = 300;
/// Files bigger than this many bytes are not searched: generated, most likely.
const GREP_MAX_FILE_BYTES: u64 = 1024 * 1024;
/// Most lines of context `grep` shows around a match.
const GREP_MAX_CONTEXT: usize = 10;
/// Most content lines a `write_file` preview shows.
const PREVIEW_MAX_LINES: usize = 30;
/// Seconds a `bash` command may run when the model does not say.
const BASH_DEFAULT_TIMEOUT: u64 = 120;
/// Most seconds a `bash` command may run, whatever the model asks for.
const BASH_MAX_TIMEOUT: u64 = 600;
/// Lines kept from each end of a `bash` stream longer than twice this.
const BASH_KEEP_LINES: usize = 150;
/// Most bytes of one `bash` stream returned; half from each end.
const BASH_MAX_BYTES: usize = 64 * 1024;
/// The line between a `bash` command's stdout and its stderr.
const STDERR_HEADER: &str = "--- stderr ---";
/// Starts the last line of a `bash` result whose command ran out of time.
const TIMED_OUT: &str = "[timed out after ";
/// Most bytes of one `bash` stream held while it runs (see [`read_all`]).
const BASH_READ_CAP: usize = 4 * 1024 * 1024;

/// What the model is told about a tool.
#[derive(Debug, Clone, PartialEq)]
pub struct ToolSpec {
    /// The name the model calls it by, e.g. `read_file`.
    pub name: String,
    /// When and why to use it, in a sentence or two.
    pub description: String,
    /// JSON schema of the arguments object.
    pub parameters: Value,
}

/// What a tool hands back to the model.
#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct ToolOutput {
    /// What the model reads. Never left empty by the shipped tools.
    pub text: String,
    /// What the tool saw, for one that looks (a screenshot); usually none.
    pub images: Vec<Image>,
}

/// Text alone, as every tool that does not look returns.
impl From<String> for ToolOutput {
    fn from(text: String) -> Self {
        Self {
            text,
            images: Vec::new(),
        }
    }
}

/// Something the model can ask the harness to do.
pub trait Tool: Send + Sync {
    /// Name, description and argument schema.
    fn spec(&self) -> ToolSpec;

    /// Runs the tool on `arguments`, the raw JSON string from the model. An
    /// error is reported to the model as the result; it does not end the turn.
    fn run(&self, arguments: &str) -> BoxFuture<'_, Result<ToolOutput>>;

    /// A few words about the text of a successful `output`, for the transcript.
    fn summarize(&self, output: &str) -> String {
        format!("{} lines", output.lines().count())
    }

    /// Whether running the tool changes anything (a file, the system). The
    /// agent asks the user before running a tool that does.
    fn mutates(&self) -> bool {
        false
    }

    /// For a mutating tool: what `run` would do with `arguments`, exactly and
    /// readably, worked out without doing it. The agent shows this to the user
    /// before asking. An error means the call cannot succeed (bad arguments, a
    /// path outside the root, text not found); the agent hands it to the model
    /// as the result without asking, so nobody approves a change that would
    /// fail anyway. The default shows the arguments as they came.
    fn preview(&self, arguments: &str) -> BoxFuture<'_, Result<String>> {
        let preview = arguments.to_owned();
        Box::pin(async move { Ok(preview) })
    }

    /// What a "yes, don't ask again" to this call covers: a front end that
    /// remembers the answer keys it by this text. The default is the tool's
    /// name, so one yes covers every later call of the tool. A tool whose
    /// calls differ too much for that (`bash`: `cargo test` is not `rm -rf`)
    /// narrows it. An error means the arguments are unusable, like a
    /// [`Tool::preview`] error.
    fn permission_scope(&self, arguments: &str) -> Result<String> {
        let _ = arguments;
        Ok(self.spec().name)
    }
}

/// The tools offered to the model for a turn.
#[derive(Clone, Default)]
pub struct ToolSet {
    tools: Vec<Arc<dyn Tool>>,
}

impl ToolSet {
    /// A set of exactly `tools`.
    pub fn new(tools: Vec<Arc<dyn Tool>>) -> Self {
        Self { tools }
    }

    /// `read_file`, `list_files` and `grep`, all confined to `root`.
    pub fn read_only(root: impl Into<PathBuf>) -> Self {
        let root = root.into();
        Self::new(vec![
            Arc::new(ReadFile { root: root.clone() }),
            Arc::new(ListFiles { root: root.clone() }),
            Arc::new(Grep { root }),
        ])
    }

    /// The read-only tools plus `edit_file` and `write_file`, all confined to
    /// `root`, and `bash` starting in `root` if [`find_bash`] finds a shell.
    pub fn standard(root: impl Into<PathBuf>) -> Self {
        Self::standard_with_shell(root, find_bash())
    }

    /// [`ToolSet::standard`] with `bash` running `shell`, or without `bash`
    /// when `shell` is `None`.
    pub fn standard_with_shell(root: impl Into<PathBuf>, shell: Option<PathBuf>) -> Self {
        let root = root.into();
        let mut tools: Vec<Arc<dyn Tool>> = vec![
            Arc::new(ReadFile { root: root.clone() }),
            Arc::new(ListFiles { root: root.clone() }),
            Arc::new(Grep { root: root.clone() }),
            Arc::new(EditFile { root: root.clone() }),
            Arc::new(WriteFile { root: root.clone() }),
        ];
        if let Some(shell) = shell {
            tools.push(Arc::new(Bash { root, shell }));
        }
        Self::new(tools)
    }

    /// This set with `more` after its own tools.
    pub fn with(&self, more: Vec<Arc<dyn Tool>>) -> Self {
        let mut tools = self.tools.clone();
        tools.extend(more);
        Self::new(tools)
    }

    /// Whether the set has a tool called `name`.
    pub fn has(&self, name: &str) -> bool {
        self.find(name).is_ok()
    }

    /// The specs of every tool, in order.
    pub fn specs(&self) -> Vec<ToolSpec> {
        self.tools.iter().map(|tool| tool.spec()).collect()
    }

    /// Runs the tool called `name`. An unknown name is an error like any other,
    /// so the model reads "unknown tool" as the result instead of the turn failing.
    pub async fn run(&self, name: &str, arguments: &str) -> Result<ToolOutput> {
        self.find(name)?.run(arguments).await
    }

    /// The tool's summary of a successful `output`.
    pub fn summarize(&self, name: &str, output: &str) -> String {
        match self.find(name) {
            Ok(tool) => tool.summarize(output),
            Err(_) => format!("{} lines", output.lines().count()),
        }
    }

    /// Whether the tool called `name` changes anything. False for an unknown
    /// name: running one only produces the "unknown tool" error.
    pub fn mutates(&self, name: &str) -> bool {
        self.find(name).is_ok_and(|tool| tool.mutates())
    }

    /// The tool's [`Tool::preview`] of a call with `arguments`.
    pub async fn preview(&self, name: &str, arguments: &str) -> Result<String> {
        self.find(name)?.preview(arguments).await
    }

    /// The tool's [`Tool::permission_scope`] of a call with `arguments`.
    pub fn permission_scope(&self, name: &str, arguments: &str) -> Result<String> {
        self.find(name)?.permission_scope(arguments)
    }

    fn find(&self, name: &str) -> Result<&Arc<dyn Tool>> {
        self.tools
            .iter()
            .find(|tool| tool.spec().name == name)
            .ok_or_else(|| anyhow!("unknown tool: {name}"))
    }
}

/// `read_file { path, offset?, limit? }`: a text file, or a run of its
/// lines, with `N: ` line numbers, capped in size.
pub struct ReadFile {
    root: PathBuf,
}

/// Arguments of `read_file`.
#[derive(Deserialize)]
struct ReadArgs {
    path: String,
    /// The first line to return, counted from 1.
    #[serde(default = "first_line")]
    offset: usize,
    /// How many lines to return.
    #[serde(default = "read_max_lines")]
    limit: usize,
}

/// The default `read_file` offset: the top of the file.
fn first_line() -> usize {
    1
}

/// The default `read_file` limit: as much as one call returns.
fn read_max_lines() -> usize {
    READ_MAX_LINES
}

impl Tool for ReadFile {
    fn spec(&self) -> ToolSpec {
        ToolSpec {
            name: "read_file".into(),
            description: format!(
                "Read a text file in the working directory. Lines are prefixed with \
                 their numbers; at most {READ_MAX_LINES} lines are returned per call. \
                 For a longer file, or to see the lines around a grep match, pass \
                 `offset` (and `limit`)."
            ),
            parameters: json!({
                "type": "object",
                "properties": {
                    "path": { "type": "string", "description": "File path, relative to the working directory" },
                    "offset": { "type": "integer", "description": "First line to return, counted from 1. Default 1" },
                    "limit": { "type": "integer", "description": format!("How many lines to return. Default and most: {READ_MAX_LINES}") }
                },
                "required": ["path"]
            }),
        }
    }

    fn run(&self, arguments: &str) -> BoxFuture<'_, Result<ToolOutput>> {
        let args = parse_args::<ReadArgs>(arguments);
        Box::pin(async move {
            let args = args?;
            let (_, text) = read_text(&self.root, &args.path).await?;
            Ok(numbered(&text, args.offset, args.limit).into())
        })
    }

    /// `31 lines` for a whole file; for part of one, which part:
    /// `lines 401-800 of 2398`.
    fn summarize(&self, output: &str) -> String {
        let note = output.lines().find(|l| l.starts_with(TRUNCATED));
        let part = note.and_then(|note| {
            let range = note.split_once("showing ")?.1;
            let range = range.split(';').next()?.trim_end_matches(']');
            Some(range.to_owned())
        });
        let shown = output.lines().filter(|l| !l.starts_with(TRUNCATED)).count();
        part.unwrap_or_else(|| format!("{shown} lines"))
    }
}

/// `text` as `N: line` rows from line `offset` (counted from 1) on, at most
/// `limit` of them and never more than [`READ_MAX_LINES`] or
/// [`READ_MAX_BYTES`]. When that is not the whole file, a closing note says
/// which lines were shown and how to get the next ones.
fn numbered(text: &str, offset: usize, limit: usize) -> String {
    let total = text.lines().count();
    let first = offset.max(1);
    let limit = limit.clamp(1, READ_MAX_LINES);
    let mut out = String::new();
    let mut shown = 0;
    for (i, line) in text.lines().enumerate().skip(first - 1) {
        let row = format!("{}: {line}\n", i + 1);
        if shown == limit || out.len() + row.len() > READ_MAX_BYTES {
            break;
        }
        out.push_str(&row);
        shown += 1;
    }
    let last = first + shown - usize::from(shown > 0);
    if first > total {
        out.push_str(&format!(
            "{TRUNCATED} the file has {total} lines; offset {first} is past its end]\n"
        ));
    } else if first > 1 || shown < total {
        let more = if last < total {
            format!("; pass offset {} for more", last + 1)
        } else {
            String::new()
        };
        out.push_str(&format!(
            "{TRUNCATED} showing lines {first}-{last} of {total}{more}]\n"
        ));
    }
    out
}

/// `list_files { path? }`: one directory level, sorted, directories end in `/`.
pub struct ListFiles {
    root: PathBuf,
}

/// Arguments of `list_files`.
#[derive(Deserialize)]
struct ListArgs {
    #[serde(default = "here")]
    path: String,
}

/// The default `list_files` path: the working directory itself.
fn here() -> String {
    ".".into()
}

impl Tool for ListFiles {
    fn spec(&self) -> ToolSpec {
        ToolSpec {
            name: "list_files".into(),
            description: "List one directory level in the working directory. \
                          Directories end in `/`; .git and target are skipped."
                .into(),
            parameters: json!({
                "type": "object",
                "properties": {
                    "path": { "type": "string", "description": "Directory, relative to the working directory. Default \".\"" }
                }
            }),
        }
    }

    fn run(&self, arguments: &str) -> BoxFuture<'_, Result<ToolOutput>> {
        let args = parse_args::<ListArgs>(arguments);
        Box::pin(async move {
            let path = args?.path;
            let dir = resolve(&self.root, &path).await?;
            let mut entries = tokio::fs::read_dir(&dir)
                .await
                .with_context(|| format!("listing {path}"))?;
            let mut names = Vec::new();
            while let Some(entry) = entries.next_entry().await? {
                let name = entry.file_name().to_string_lossy().into_owned();
                if LIST_SKIP.contains(&name.as_str()) {
                    continue;
                }
                let is_dir = entry.file_type().await?.is_dir();
                names.push(if is_dir { format!("{name}/") } else { name });
            }
            names.sort();
            Ok(names.join("\n").into())
        })
    }

    fn summarize(&self, output: &str) -> String {
        format!("{} entries", output.lines().count())
    }
}

/// `grep { pattern, path?, glob?, ignore_case?, context? }`: the lines that
/// match a regular expression, as `path:line: text`, in one file or in every
/// text file under a directory.
///
/// Under a directory the files are the ones git would show (tracked, or
/// untracked and not ignored), so build output and dependencies stay out;
/// where git cannot say, everything but [`GREP_SKIP`] is searched.
pub struct Grep {
    root: PathBuf,
}

/// Arguments of `grep`.
#[derive(Deserialize)]
struct GrepArgs {
    pattern: String,
    #[serde(default = "here")]
    path: String,
    glob: Option<String>,
    #[serde(default)]
    ignore_case: bool,
    #[serde(default)]
    context: usize,
}

impl Tool for Grep {
    fn spec(&self) -> ToolSpec {
        ToolSpec {
            name: "grep".into(),
            description: format!(
                "Search file contents in the working directory for a regular \
                 expression. Returns matching lines as `path:line: text`, at most \
                 {GREP_MAX_MATCHES}; use it to find where something is defined or \
                 used, then read_file with `offset` to see around a match. \
                 Ignored files (build output, dependencies) are not searched."
            ),
            parameters: json!({
                "type": "object",
                "properties": {
                    "pattern": { "type": "string", "description": "Regular expression (Rust regex syntax), e.g. \"fn \\\\w+_models\" or \"TODO\"" },
                    "path": { "type": "string", "description": "File or directory to search, relative to the working directory. Default \".\"" },
                    "glob": { "type": "string", "description": "Only search files whose name or path matches, e.g. \"*.rs\" or \"src/**/*.{ts,tsx}\"" },
                    "ignore_case": { "type": "boolean", "description": "Match letters regardless of case. Default false" },
                    "context": { "type": "integer", "description": format!("Lines to show before and after each match. Default 0, most {GREP_MAX_CONTEXT}") }
                },
                "required": ["pattern"]
            }),
        }
    }

    fn run(&self, arguments: &str) -> BoxFuture<'_, Result<ToolOutput>> {
        let args = parse_args::<GrepArgs>(arguments);
        Box::pin(async move {
            let args = args?;
            let pattern = regex::RegexBuilder::new(&args.pattern)
                .case_insensitive(args.ignore_case)
                .build()
                .map_err(|err| anyhow!("bad pattern: {err}"))?;
            let root = tokio::fs::canonicalize(&self.root).await?;
            let start = resolve(&self.root, &args.path).await?;
            let files = if start.is_dir() {
                files_under(&start).await
            } else {
                vec![start]
            };
            // Reading a whole tree is slow work for the async runtime's threads.
            let search = move || search_files(&root, files, &pattern, &args);
            tokio::task::spawn_blocking(search)
                .await
                .map(ToolOutput::from)
                .context("the search stopped early")
        })
    }

    /// The closing `[12 matches in 4 files]` line, without its brackets.
    fn summarize(&self, output: &str) -> String {
        let last = output.lines().last().unwrap_or_default();
        let summary = last.strip_prefix('[').and_then(|s| s.strip_suffix(']'));
        summary.unwrap_or(last).to_owned()
    }
}

/// The files under `dir`, sorted: what `git ls-files` lists there (tracked,
/// or untracked and not ignored), else, where that fails (no git, not a
/// repository), every file not under a [`GREP_SKIP`] directory.
async fn files_under(dir: &Path) -> Vec<PathBuf> {
    let listed = tokio::process::Command::new("git")
        .arg("-C")
        .arg(dir)
        .args([
            "ls-files",
            "--cached",
            "--others",
            "--exclude-standard",
            "-z",
        ])
        .stdin(Stdio::null())
        .stderr(Stdio::null())
        .output()
        .await;
    let mut files: Vec<PathBuf> = match listed {
        Ok(output) if output.status.success() => output
            .stdout
            .split(|&byte| byte == 0)
            .filter(|name| !name.is_empty())
            .map(|name| dir.join(String::from_utf8_lossy(name).as_ref()))
            .collect(),
        _ => {
            let dir = dir.to_owned();
            let walked = tokio::task::spawn_blocking(move || {
                let mut files = Vec::new();
                walk(&dir, &mut files);
                files
            });
            walked.await.unwrap_or_default()
        }
    };
    files.sort();
    files.dedup();
    files
}

/// Adds every file under `dir` to `files`, leaving [`GREP_SKIP`] directories
/// out and not following links to directories.
fn walk(dir: &Path, files: &mut Vec<PathBuf>) {
    let Ok(entries) = std::fs::read_dir(dir) else {
        return;
    };
    for entry in entries.flatten() {
        let Ok(kind) = entry.file_type() else {
            continue;
        };
        let name = entry.file_name();
        if kind.is_dir() {
            if !GREP_SKIP.iter().any(|skip| name == *skip) {
                walk(&entry.path(), files);
            }
        } else if kind.is_file() {
            files.push(entry.path());
        }
    }
}

/// Searches `files` for `pattern` and writes the result: `path:line: text`
/// for a match and `path-line- text` for a line of context, paths relative
/// to `root`, `--` between runs of lines that are apart; then a closing
/// `[N matches in M files]`. A file that is too big, not text, or gone is
/// passed over. Past [`GREP_MAX_MATCHES`] matches are only counted.
fn search_files(
    root: &Path,
    files: Vec<PathBuf>,
    pattern: &regex::Regex,
    args: &GrepArgs,
) -> String {
    let context = args.context.min(GREP_MAX_CONTEXT);
    let mut out = String::new();
    let (mut matches, mut matched_files) = (0, 0);
    for file in files {
        let shown = file.strip_prefix(root).unwrap_or(&file);
        let shown = shown.to_string_lossy().replace('\\', "/");
        if let Some(glob) = &args.glob
            && !glob_matches(glob, &shown)
        {
            continue;
        }
        let small = std::fs::metadata(&file).is_ok_and(|meta| meta.len() <= GREP_MAX_FILE_BYTES);
        let Some(text) = small.then(|| std::fs::read(&file).ok()).flatten() else {
            continue;
        };
        let Ok(text) = String::from_utf8(text) else {
            continue;
        };
        if text.contains('\0') {
            continue;
        }
        let lines: Vec<&str> = text.lines().collect();
        let hits: Vec<usize> = (0..lines.len())
            .filter(|&i| pattern.is_match(lines[i]))
            .collect();
        if hits.is_empty() {
            continue;
        }
        matched_files += 1;
        // The last line written for this file, so context does not repeat.
        let mut written: Option<usize> = None;
        for &hit in &hits {
            matches += 1;
            if matches > GREP_MAX_MATCHES {
                continue;
            }
            let from = hit
                .saturating_sub(context)
                .max(written.map_or(0, |w| w + 1));
            let to = (hit + context).min(lines.len() - 1);
            if context > 0 && written.is_some_and(|w| from > w + 1) {
                out.push_str("--\n");
            }
            for (i, line) in lines.iter().enumerate().take(to + 1).skip(from) {
                let mut line: String = line.chars().take(GREP_MAX_LINE).collect();
                if line.len() < lines[i].len() {
                    line.push('…');
                }
                let mark = if hits.binary_search(&i).is_ok() {
                    ':'
                } else {
                    '-'
                };
                out.push_str(&format!("{shown}{mark}{}{mark} {line}\n", i + 1));
            }
            written = Some(to);
        }
        if context > 0 && matches <= GREP_MAX_MATCHES {
            out.push_str("--\n");
        }
    }
    if matches == 0 {
        return "[no matches]".to_owned();
    }
    let count = |n: usize, one: &str, many: &str| {
        let word = if n == 1 { one } else { many };
        format!("{n} {word}")
    };
    let found = format!(
        "{} in {}",
        count(matches, "match", "matches"),
        count(matched_files, "file", "files")
    );
    if matches > GREP_MAX_MATCHES {
        out.push_str(&format!(
            "[{found}; showing the first {GREP_MAX_MATCHES}: narrow the pattern, path or glob]"
        ));
    } else {
        out.push_str(&format!("[{found}]"));
    }
    out
}

/// Whether the file at `path` (relative, `/` between parts) matches `glob`:
/// `*` is any run of characters within a name, `**` any run at all, `?` one
/// character, and `{a,b}` either of `a` and `b`. A glob without a `/` is
/// matched against the file's name alone, so `*.rs` finds Rust files anywhere.
fn glob_matches(glob: &str, path: &str) -> bool {
    // `{a,b}`: try the glob once with each alternative in its place.
    if let Some(open) = glob.find('{')
        && let Some(close) = glob[open..].find('}').map(|at| at + open)
    {
        let (before, after) = (&glob[..open], &glob[close + 1..]);
        return glob[open + 1..close]
            .split(',')
            .any(|choice| glob_matches(&format!("{before}{choice}{after}"), path));
    }
    let text = if glob.contains('/') {
        path
    } else {
        path.rsplit('/').next().unwrap_or(path)
    };
    let glob: Vec<char> = glob.chars().collect();
    let text: Vec<char> = text.chars().collect();
    wildcard_matches(&glob, &text)
}

/// [`glob_matches`] once the alternatives are out, character by character.
fn wildcard_matches(glob: &[char], text: &[char]) -> bool {
    match glob {
        [] => text.is_empty(),
        // `**/` also matches no directory at all: `src/**/a.rs` is `src/a.rs` too.
        ['*', '*', '/', rest @ ..] => {
            wildcard_matches(rest, text)
                || (0..text.len())
                    .filter(|&i| text[i] == '/')
                    .any(|i| wildcard_matches(rest, &text[i + 1..]))
        }
        ['*', '*', rest @ ..] => (0..=text.len()).any(|i| wildcard_matches(rest, &text[i..])),
        ['*', rest @ ..] => (0..=text.len())
            .take_while(|&i| i == 0 || text[i - 1] != '/')
            .any(|i| wildcard_matches(rest, &text[i..])),
        ['?', rest @ ..] => {
            text.first().is_some_and(|&c| c != '/') && wildcard_matches(rest, &text[1..])
        }
        [c, rest @ ..] => text.first() == Some(c) && wildcard_matches(rest, &text[1..]),
    }
}

/// `edit_file { path, old, new }`: replaces the one occurrence of `old` in a
/// text file with `new`, leaving every other byte as it was (line endings too).
pub struct EditFile {
    root: PathBuf,
}

/// Arguments of `edit_file`.
#[derive(Deserialize)]
struct EditArgs {
    path: String,
    old: String,
    new: String,
}

/// Where an edit lands, found without changing anything.
struct EditPlan {
    /// The resolved file.
    full: PathBuf,
    /// The file as it is now.
    text: String,
    /// Byte offset of `old` in `text`.
    at: usize,
    /// Line number (from 1) where `old` starts.
    line: usize,
    /// The text being replaced: the model's `old`, or that with
    /// [`strip_line_numbers`] applied when only that matched.
    old: String,
    /// The text put in its place: the model's `new`, stripped likewise when
    /// `old` was and `new` has the same `N: ` rows.
    new: String,
}

impl EditFile {
    /// Reads the file and finds the single occurrence of `old`. Both `preview`
    /// and `run` call this, so `run` checks the file as it is when the user
    /// says yes, not as it was when they were asked.
    ///
    /// When `old` is not in the file but is `read_file` rows pasted verbatim
    /// (`3: - bread`), the rows without their numbers are looked for instead,
    /// and used if they occur once; `new` loses its numbers too if it has them.
    async fn plan(&self, args: &EditArgs) -> Result<EditPlan> {
        if args.old.is_empty() {
            bail!("old text is empty; give the exact text to replace");
        }
        let (full, text) = read_text(&self.root, &args.path).await?;
        let path = &args.path;
        let (mut old, mut new) = (args.old.clone(), args.new.clone());
        let mut found = occurrences(&text, &old);
        if found.is_empty()
            && let Some(stripped) = strip_line_numbers(&args.old)
            && !stripped.is_empty()
            && let [at] = occurrences(&text, &stripped)[..]
        {
            found = vec![at];
            old = stripped;
            if let Some(stripped) = strip_line_numbers(&args.new) {
                new = stripped;
            }
        }
        match found[..] {
            [] => bail!("old text not found in {path}"),
            [at] => Ok(EditPlan {
                line: text[..at].matches('\n').count() + 1,
                full,
                text,
                at,
                old,
                new,
            }),
            ref found => bail!(
                "old text found {} times in {path}; include more surrounding lines so it is unique",
                found.len()
            ),
        }
    }
}

impl Tool for EditFile {
    fn spec(&self) -> ToolSpec {
        ToolSpec {
            name: "edit_file".into(),
            description: "Replace one exact snippet in an existing text file. Read the file \
                          first. `old` must match the file exactly and occur only once, so \
                          include enough surrounding lines to make it unique. The `N: ` line \
                          numbers that read_file shows are not part of the file; do not \
                          include them in `old` or `new`."
                .into(),
            parameters: json!({
                "type": "object",
                "properties": {
                    "path": { "type": "string", "description": "File path, relative to the working directory" },
                    "old": { "type": "string", "description": "The exact text to replace, as it appears in the file" },
                    "new": { "type": "string", "description": "The text to put in its place" }
                },
                "required": ["path", "old", "new"]
            }),
        }
    }

    fn run(&self, arguments: &str) -> BoxFuture<'_, Result<ToolOutput>> {
        let args = parse_args::<EditArgs>(arguments);
        Box::pin(async move {
            let args = args?;
            let EditPlan {
                full,
                mut text,
                at,
                line,
                old,
                new,
            } = self.plan(&args).await?;
            text.replace_range(at..at + old.len(), &new);
            tokio::fs::write(&full, text)
                .await
                .with_context(|| format!("writing {}", args.path))?;
            let done = format!(
                "replaced {} with {} at line {line}",
                count_lines(old.lines().count()),
                new.lines().count()
            );
            Ok(done.into())
        })
    }

    fn summarize(&self, output: &str) -> String {
        output.to_owned()
    }

    fn mutates(&self) -> bool {
        true
    }

    /// `edit <path> at line N`, then one `- ` line per old line and one `+ `
    /// line per new line.
    fn preview(&self, arguments: &str) -> BoxFuture<'_, Result<String>> {
        let args = parse_args::<EditArgs>(arguments);
        Box::pin(async move {
            let args = args?;
            let plan = self.plan(&args).await?;
            let mut out = format!("edit {} at line {}", args.path, plan.line);
            for line in plan.old.lines() {
                out.push_str(&format!("\n- {line}"));
            }
            for line in plan.new.lines() {
                out.push_str(&format!("\n+ {line}"));
            }
            Ok(out)
        })
    }
}

/// Byte offsets of every occurrence of `needle` (not empty) in `haystack`,
/// overlapping ones included: `aa` occurs twice in `aaa`, so it is ambiguous.
fn occurrences(haystack: &str, needle: &str) -> Vec<usize> {
    let step = needle.chars().next().map_or(1, char::len_utf8);
    let mut found = Vec::new();
    let mut from = 0;
    while let Some(i) = haystack[from..].find(needle) {
        found.push(from + i);
        from += i + step;
    }
    found
}

/// `text` without the `N: ` prefixes [`numbered`] puts on `read_file` rows,
/// or `None` if it is not such rows: every line must start with a number and
/// `: ` (or just `:` for a blank line, whose trailing space a model may drop),
/// and the numbers must count up by one. Line endings are kept.
///
/// A model sometimes pastes the rows it read into `edit_file`'s `old`. A file
/// whose lines really start like that is unaffected: `edit_file` tries the
/// text as given first.
fn strip_line_numbers(text: &str) -> Option<String> {
    let mut out = String::with_capacity(text.len());
    let mut next: Option<usize> = None;
    for row in text.split_inclusive('\n') {
        let digits = row.len() - row.trim_start_matches(|c: char| c.is_ascii_digit()).len();
        let n: usize = row[..digits].parse().ok()?;
        if next.is_some_and(|next| next != n) {
            return None;
        }
        next = Some(n + 1);
        let rest = row[digits..].strip_prefix(':')?;
        let line = match rest.strip_prefix(' ') {
            Some(line) => line,
            None if matches!(rest, "" | "\n" | "\r\n") => rest,
            None => return None,
        };
        out.push_str(line);
    }
    next.map(|_| out)
}

/// `write_file { path, content }`: creates a file, or replaces a whole one.
pub struct WriteFile {
    root: PathBuf,
}

/// Arguments of `write_file`.
#[derive(Deserialize)]
struct WriteArgs {
    path: String,
    content: String,
}

impl WriteFile {
    /// The resolved target, and how many lines it has now (`None` if it does
    /// not exist yet). A directory is refused.
    async fn target(&self, path: &str) -> Result<(PathBuf, Option<usize>)> {
        let full = resolve_new(&self.root, path).await?;
        match tokio::fs::metadata(&full).await {
            Ok(meta) if meta.is_dir() => bail!("{path} is a directory"),
            Ok(_) => {
                let bytes = tokio::fs::read(&full)
                    .await
                    .with_context(|| format!("reading {path}"))?;
                let lines = String::from_utf8_lossy(&bytes).lines().count();
                Ok((full, Some(lines)))
            }
            Err(_) => Ok((full, None)),
        }
    }
}

impl Tool for WriteFile {
    fn spec(&self) -> ToolSpec {
        ToolSpec {
            name: "write_file".into(),
            description: "Create a new text file, or replace the whole content of one. \
                          Missing parent directories are created. For a small change to an \
                          existing file use edit_file instead."
                .into(),
            parameters: json!({
                "type": "object",
                "properties": {
                    "path": { "type": "string", "description": "File path, relative to the working directory" },
                    "content": { "type": "string", "description": "The complete new content of the file" }
                },
                "required": ["path", "content"]
            }),
        }
    }

    fn run(&self, arguments: &str) -> BoxFuture<'_, Result<ToolOutput>> {
        let args = parse_args::<WriteArgs>(arguments);
        Box::pin(async move {
            let WriteArgs { path, content } = args?;
            let (full, _) = self.target(&path).await?;
            if let Some(parent) = full.parent() {
                tokio::fs::create_dir_all(parent)
                    .await
                    .with_context(|| format!("creating the directories of {path}"))?;
            }
            tokio::fs::write(&full, &content)
                .await
                .with_context(|| format!("writing {path}"))?;
            let done = format!("wrote {path} ({})", count_lines(content.lines().count()));
            Ok(done.into())
        })
    }

    fn summarize(&self, output: &str) -> String {
        output.to_owned()
    }

    fn mutates(&self) -> bool {
        true
    }

    /// `create <path> (N lines)` or `overwrite <path> (M lines → N lines)`,
    /// then the new content as `+ ` lines, cut after [`PREVIEW_MAX_LINES`].
    fn preview(&self, arguments: &str) -> BoxFuture<'_, Result<String>> {
        let args = parse_args::<WriteArgs>(arguments);
        Box::pin(async move {
            let WriteArgs { path, content } = args?;
            let (_, before) = self.target(&path).await?;
            let total = content.lines().count();
            let after = count_lines(total);
            let mut out = match before {
                None => format!("create {path} ({after})"),
                Some(before) => format!("overwrite {path} ({} → {after})", count_lines(before)),
            };
            for line in content.lines().take(PREVIEW_MAX_LINES) {
                out.push_str(&format!("\n+ {line}"));
            }
            if total > PREVIEW_MAX_LINES {
                let more = total - PREVIEW_MAX_LINES;
                let unit = if more == 1 { "line" } else { "lines" };
                out.push_str(&format!("\n… ({more} more {unit})"));
            }
            Ok(out)
        })
    }
}

/// `bash { command, timeout_seconds? }`: runs `<shell> -c <command>` in the
/// root and returns its exit code, stdout and stderr (see [`Bash::execute`]).
///
/// The command gets no stdin, since nobody would ever type into it, and is
/// killed when it runs out of time or when its future is dropped (the turn was
/// aborted). A non-zero exit is not a tool error: the tool did its job, and the
/// model reads the exit code.
pub struct Bash {
    root: PathBuf,
    shell: PathBuf,
}

/// Arguments of `bash`.
#[derive(Deserialize)]
struct BashArgs {
    command: String,
    timeout_seconds: Option<u64>,
}

impl BashArgs {
    /// The command and its timeout in seconds, from the model's arguments. A
    /// blank command is refused; the timeout defaults to
    /// [`BASH_DEFAULT_TIMEOUT`] and is clamped to 1..=[`BASH_MAX_TIMEOUT`].
    fn parse(arguments: &str) -> Result<(String, u64)> {
        let args = parse_args::<BashArgs>(arguments)?;
        if args.command.trim().is_empty() {
            bail!("empty command");
        }
        let timeout = args
            .timeout_seconds
            .unwrap_or(BASH_DEFAULT_TIMEOUT)
            .clamp(1, BASH_MAX_TIMEOUT);
        Ok((args.command, timeout))
    }
}

impl Bash {
    /// Runs `command` for at most `timeout` seconds and reports on it:
    ///
    /// ```text
    /// exit code: 0
    /// <stdout>
    /// --- stderr ---
    /// <stderr>
    /// ```
    ///
    /// The stderr part is left out when there is none; empty stdout is just
    /// left out, so stderr alone still comes under its header. Each stream is
    /// cut by [`cap_stream`]. A command that runs out of time is killed; it
    /// has `exit code: none`, keeps what it printed, and ends with
    /// `[timed out after N s]`.
    async fn execute(&self, command: &str, timeout: u64) -> Result<String> {
        let mut child = tokio::process::Command::new(&self.shell)
            .arg("-c")
            .arg(command)
            .current_dir(&self.root)
            .stdin(Stdio::null())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            // An aborted turn drops this future, and the child with it.
            .kill_on_drop(true)
            .spawn()
            .with_context(|| format!("starting {}", self.shell.display()))?;
        let mut stdout_pipe = child.stdout.take().context("no stdout pipe")?;
        let mut stderr_pipe = child.stderr.take().context("no stderr pipe")?;
        // Declared after `child`, so on an abort it is dropped first, while
        // the child is still there to find its descendants by.
        let mut tree = KillTree(child.id());
        let (mut stdout, mut stderr) = (Vec::new(), Vec::new());
        // Both pipes are drained while waiting, so a chatty command never
        // blocks on a full pipe.
        let finished = tokio::time::timeout(Duration::from_secs(timeout), async {
            let (_, _, status) = tokio::join!(
                read_all(&mut stdout_pipe, &mut stdout),
                read_all(&mut stderr_pipe, &mut stderr),
                child.wait()
            );
            status
        })
        .await;
        let (code, timed_out) = match finished {
            Ok(status) => {
                // Exited: its id may be reused, so nothing to kill any more.
                tree.0 = None;
                (status.context("waiting for the command")?.code(), false)
            }
            Err(_) => {
                drop(tree);
                // It may have just exited on its own; either way it is gone.
                let _ = child.kill().await;
                (None, true)
            }
        };

        let code = code.map_or_else(|| "none".to_owned(), |code| code.to_string());
        let mut out = format!("exit code: {code}");
        let stdout = cap_stream(&String::from_utf8_lossy(&stdout));
        let stderr = cap_stream(&String::from_utf8_lossy(&stderr));
        if !stdout.is_empty() {
            out.push_str(&format!("\n{stdout}"));
        }
        if !stderr.is_empty() {
            out.push_str(&format!("\n{STDERR_HEADER}\n{stderr}"));
        }
        if timed_out {
            out.push_str(&format!("\n{TIMED_OUT}{timeout} s]"));
        }
        Ok(out)
    }
}

impl Tool for Bash {
    fn spec(&self) -> ToolSpec {
        ToolSpec {
            name: "bash".into(),
            description: format!(
                "Run a bash command in the working directory and get its exit code, \
                 stdout and stderr. Use it to build, run tests and check your work; use \
                 read_file and list_files to read. There is no stdin, so interactive \
                 commands cannot work. Long output keeps its first and last \
                 {BASH_KEEP_LINES} lines."
            ),
            parameters: json!({
                "type": "object",
                "properties": {
                    "command": { "type": "string", "description": "The command, run with `bash -c`" },
                    "timeout_seconds": {
                        "type": "integer",
                        "description": format!(
                            "Seconds before the command is killed. Default {BASH_DEFAULT_TIMEOUT}, at most {BASH_MAX_TIMEOUT}"
                        )
                    }
                },
                "required": ["command"]
            }),
        }
    }

    fn run(&self, arguments: &str) -> BoxFuture<'_, Result<ToolOutput>> {
        let args = BashArgs::parse(arguments);
        Box::pin(async move {
            let (command, timeout) = args?;
            self.execute(&command, timeout).await.map(ToolOutput::from)
        })
    }

    /// `exit 0, 12 lines`, or `timed out, 3 lines`: how it ended, and how many
    /// lines of output came back (the headers and cut markers not counted).
    fn summarize(&self, output: &str) -> String {
        let mut lines = output.lines();
        let code = lines
            .next()
            .and_then(|first| first.strip_prefix("exit code: "));
        let mut rest: Vec<&str> = lines.collect();
        let timed_out = rest.last().is_some_and(|last| last.starts_with(TIMED_OUT));
        if timed_out {
            rest.pop();
        }
        if let Some(header) = rest.iter().position(|line| *line == STDERR_HEADER) {
            rest.remove(header);
        }
        let shown = rest.iter().filter(|line| !is_omitted_marker(line)).count();
        let ended = match code {
            _ if timed_out => "timed out".to_owned(),
            Some(code) => format!("exit {code}"),
            None => "done".to_owned(),
        };
        format!("{ended}, {}", count_lines(shown))
    }

    fn mutates(&self) -> bool {
        true
    }

    /// `$ <command>`, and `(timeout N s)` under it when the model asked for
    /// another timeout than the default.
    fn preview(&self, arguments: &str) -> BoxFuture<'_, Result<String>> {
        let args = BashArgs::parse(arguments);
        Box::pin(async move {
            let (command, timeout) = args?;
            let mut out = format!("$ {command}");
            if timeout != BASH_DEFAULT_TIMEOUT {
                out.push_str(&format!("\n(timeout {timeout} s)"));
            }
            Ok(out)
        })
    }

    /// `bash: <command>`, trimmed and with every run of whitespace made one
    /// space, so a yes to `cargo test` covers `cargo  test` but not `rm -rf .`.
    fn permission_scope(&self, arguments: &str) -> Result<String> {
        let (command, _) = BashArgs::parse(arguments)?;
        let words: Vec<&str> = command.split_whitespace().collect();
        Ok(format!("bash: {}", words.join(" ")))
    }
}

/// On Windows, kills the process with this id and all its descendants when
/// dropped, unless the id has been taken out.
///
/// `kill_on_drop` (and `Child::kill`) end only the process `bash` started,
/// and on Windows that is not enough: Git's `bin\bash.exe` is a launcher that
/// runs the real `usr\bin\bash.exe`, which runs the command, and killing a
/// parent there leaves its children running. A timed-out or cancelled
/// `cargo build` would go on in the background. `taskkill /T` ends the whole
/// tree. It waits for `taskkill` (well under a second), which is acceptable
/// on the paths that drop this: a timeout or an aborted turn.
///
/// Elsewhere it does nothing: killing the child ends the shell, and `bash -c`
/// runs a lone command in place of itself. The other processes of a pipeline
/// or a background job can outlive it there.
struct KillTree(Option<u32>);

impl Drop for KillTree {
    fn drop(&mut self) {
        if cfg!(windows)
            && let Some(pid) = self.0.take()
        {
            let _ = std::process::Command::new("taskkill")
                .args(["/T", "/F", "/PID", &pid.to_string()])
                .stdin(Stdio::null())
                .stdout(Stdio::null())
                .stderr(Stdio::null())
                .status();
        }
    }
}

/// Appends everything `pipe` yields to `buf` until it closes or fails. Bytes
/// land in `buf` as they arrive, so a read cut short (the command timed out)
/// keeps what came before. Past [`BASH_READ_CAP`] the middle is dropped as
/// it streams in, so a runaway command cannot fill memory; only the ends are
/// returned anyway (the omitted count then covers only what was held).
async fn read_all(pipe: &mut (impl AsyncRead + Unpin), buf: &mut Vec<u8>) {
    let mut chunk = [0; 8192];
    while let Ok(n @ 1..) = pipe.read(&mut chunk).await {
        buf.extend_from_slice(&chunk[..n]);
        if buf.len() > BASH_READ_CAP {
            buf.drain(BASH_MAX_BYTES..buf.len() - BASH_READ_CAP / 2);
        }
    }
}

/// One stream of `bash` output for the model: its lines joined by `\n` (CRLF
/// read as LF, no final newline). More than twice [`BASH_KEEP_LINES`] lines
/// keep that many from each end with `[… N lines omitted …]` between; if that
/// is still over [`BASH_MAX_BYTES`], half of it is kept from each end with
/// `[… N bytes omitted …]` between. The end of a build or test log is where
/// the error is, so both ends are kept rather than just the start.
fn cap_stream(text: &str) -> String {
    let lines: Vec<&str> = text.lines().collect();
    let mut out = if lines.len() > 2 * BASH_KEEP_LINES {
        let omitted = lines.len() - 2 * BASH_KEEP_LINES;
        format!(
            "{}\n[… {omitted} lines omitted …]\n{}",
            lines[..BASH_KEEP_LINES].join("\n"),
            lines[lines.len() - BASH_KEEP_LINES..].join("\n")
        )
    } else {
        lines.join("\n")
    };
    if out.len() > BASH_MAX_BYTES {
        let head = out.floor_char_boundary(BASH_MAX_BYTES / 2);
        let tail = out.ceil_char_boundary(out.len() - BASH_MAX_BYTES / 2);
        out = format!(
            "{}\n[… {} bytes omitted …]\n{}",
            &out[..head],
            tail - head,
            &out[tail..]
        );
    }
    out
}

/// Whether `line` is a marker [`cap_stream`] put in place of what it cut.
fn is_omitted_marker(line: &str) -> bool {
    line.starts_with("[… ") && line.ends_with(" omitted …]")
}

/// The bash that runs `bash` commands, if this machine has one.
///
/// On Windows that must be Git for Windows's bash ("Git Bash"). The
/// `bash.exe` in `System32` (and its alias in `WindowsApps`) starts WSL
/// instead: a Linux VM with its own filesystem and its own tools, where the
/// working directory is a `/mnt/c/...` path and `cargo` is not the user's
/// `cargo`. So Git's bash is looked for first, near the `git` on PATH (whose
/// `--exec-path`, `<git>\mingw64\libexec\git-core`, lies inside its install
/// directory) and then at the default install path; any other `bash.exe` on
/// PATH comes last, and never one of the WSL launchers. `<git>\bin\bash.exe`
/// is preferred to `<git>\usr\bin\bash.exe`: it sets up PATH so the Unix tools
/// are found even when they are not on the user's PATH.
///
/// Elsewhere it is `bash` on PATH, else `/bin/bash`.
pub fn find_bash() -> Option<PathBuf> {
    if cfg!(windows) {
        let program_files = std::env::var_os("ProgramFiles")
            .map_or_else(|| PathBuf::from(r"C:\Program Files"), PathBuf::from);
        let near_git: Vec<PathBuf> = git_exec_path()
            .iter()
            .flat_map(|exec| exec.ancestors().skip(1).take(3))
            .flat_map(|dir| [dir.join(r"bin\bash.exe"), dir.join(r"usr\bin\bash.exe")])
            .collect();
        let installed = program_files.join(r"Git\bin\bash.exe");
        near_git
            .into_iter()
            .chain([installed])
            .find(|path| path.is_file())
            .or_else(|| {
                on_path("bash.exe")
                    .into_iter()
                    .find(|path| !is_wsl_launcher(path))
            })
    } else {
        let fallback = PathBuf::from("/bin/bash");
        on_path("bash")
            .into_iter()
            .next()
            .or_else(|| fallback.is_file().then_some(fallback))
    }
}

/// What `git --exec-path` prints, if `git` runs.
fn git_exec_path() -> Option<PathBuf> {
    let output = std::process::Command::new("git")
        .arg("--exec-path")
        .stdin(Stdio::null())
        .stderr(Stdio::null())
        .output()
        .ok()?;
    let path = String::from_utf8_lossy(&output.stdout).trim().to_owned();
    (output.status.success() && !path.is_empty()).then(|| PathBuf::from(path))
}

/// Every file called `file` in a directory on PATH, in PATH order.
pub(crate) fn on_path(file: &str) -> Vec<PathBuf> {
    let Some(path) = std::env::var_os("PATH") else {
        return Vec::new();
    };
    std::env::split_paths(&path)
        .map(|dir| dir.join(file))
        .filter(|candidate| candidate.is_file())
        .collect()
}

/// Whether `path` is one of Windows's `bash.exe` launchers for WSL (see
/// [`find_bash`]), going by the directory it is in.
fn is_wsl_launcher(path: &Path) -> bool {
    path.parent().and_then(Path::file_name).is_some_and(|dir| {
        let dir = dir.to_string_lossy().to_ascii_lowercase();
        dir == "system32" || dir == "windowsapps"
    })
}

/// `1 line`, `3 lines`.
fn count_lines(n: usize) -> String {
    if n == 1 {
        "1 line".to_owned()
    } else {
        format!("{n} lines")
    }
}

/// Parses a tool's JSON arguments. Empty text counts as `{}`: some models send
/// that for a call with no arguments.
pub(crate) fn parse_args<T: DeserializeOwned>(arguments: &str) -> Result<T> {
    let arguments = if arguments.trim().is_empty() {
        "{}"
    } else {
        arguments
    };
    serde_json::from_str(arguments).with_context(|| format!("bad arguments {arguments}"))
}

/// The text file at `path` under `root`, with its resolved path. Refused if
/// it is outside the root, missing, a directory, or not UTF-8 text without
/// NUL bytes.
async fn read_text(root: &Path, path: &str) -> Result<(PathBuf, String)> {
    let full = resolve(root, path).await?;
    if full.is_dir() {
        bail!("{path} is a directory; use list_files");
    }
    let bytes = tokio::fs::read(&full)
        .await
        .with_context(|| format!("reading {path}"))?;
    match String::from_utf8(bytes) {
        Ok(text) if !text.contains('\0') => Ok((full, text)),
        _ => bail!("{path} is not a text file"),
    }
}

/// `path` joined to `root`, refused if it lands outside `root` once `..` and
/// links are resolved. The path must exist (canonicalizing needs it to); for
/// one that may not exist yet, see [`resolve_new`].
async fn resolve(root: &Path, path: &str) -> Result<PathBuf> {
    let root = tokio::fs::canonicalize(root)
        .await
        .with_context(|| format!("working directory {}", root.display()))?;
    let full = tokio::fs::canonicalize(root.join(path))
        .await
        .with_context(|| format!("{path} not found"))?;
    if !full.starts_with(&root) {
        bail!("{path} is outside the working directory");
    }
    Ok(full)
}

/// `path` joined to `root`, for a file that may not exist yet (`write_file`).
///
/// [`resolve`] cannot check such a path, since only existing paths can be
/// canonicalized, so this checks in two steps:
/// 1. By the text alone: absolute paths and `..` components are refused
///    outright, so the joined path cannot climb out of the root.
/// 2. On disk: the deepest part of the joined path that exists (the file
///    itself, or an ancestor directory, at worst the root) is canonicalized and
///    must lie inside the root. That catches a symlink, to a directory or to
///    the file, that points out; a dangling link cannot be canonicalized and
///    is refused too. Everything below that part does not exist yet, so
///    creating it puts it inside the root.
async fn resolve_new(root: &Path, path: &str) -> Result<PathBuf> {
    let mut relative = PathBuf::new();
    for part in Path::new(path).components() {
        match part {
            Component::Normal(name) => relative.push(name),
            Component::CurDir => {}
            Component::ParentDir => {
                bail!("{path}: `..` is not allowed; give a path inside the working directory")
            }
            Component::RootDir | Component::Prefix(_) => {
                bail!("{path} is absolute; give a path relative to the working directory")
            }
        }
    }
    if relative.as_os_str().is_empty() {
        bail!("{path:?} does not name a file");
    }

    let root = tokio::fs::canonicalize(root)
        .await
        .with_context(|| format!("working directory {}", root.display()))?;
    let full = root.join(relative);
    let mut existing = full.as_path();
    // `symlink_metadata` sees a link itself, dangling or not.
    while tokio::fs::symlink_metadata(existing).await.is_err() {
        existing = existing
            .parent()
            .with_context(|| format!("{path}: no part of it exists"))?;
    }
    let real = tokio::fs::canonicalize(existing)
        .await
        .with_context(|| format!("{path} cannot be resolved"))?;
    if !real.starts_with(&root) {
        bail!("{path} is outside the working directory");
    }
    Ok(full)
}
