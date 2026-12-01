//! Markdown for the transcript, and wrapping that keeps its indent.
//!
//! A model's reply is Markdown more often than not. [`render`] turns it into
//! styled lines: headings, lists, quotes, rules, tables, code blocks and the
//! inline marks (`**bold**`, `*italic*`, `` `code` ``, links). It is not a
//! full Markdown parser: it reads line by line, which is what a reply still
//! streaming in needs, and anything it does not know is shown as it came.
//!
//! Every line is wrapped here rather than by the terminal widget, so a wrapped
//! line carries on under its own text instead of at the left edge:
//!
//! ```text
//!   • a list item that is too long for one line carries on here,
//!     under its text, not under its bullet
//! ```

use ratatui::{
    style::{Modifier, Style},
    text::{Line, Span},
};
use unicode_width::{UnicodeWidthChar, UnicodeWidthStr};

/// What every line of a reply starts with.
const INDENT: &str = "  ";

/// The widest a rule (`---`) is drawn.
const RULE_WIDTH: usize = 40;

/// Below this much room for text, a wrapped line gives its indent up.
const MIN_TEXT_WIDTH: usize = 12;

/// One character and how it is drawn.
type Cell = (char, Style);

/// `text` as Markdown, wrapped to `width` columns. `lead` (two columns wide,
/// the reply's bullet) stands in for the indent of the first line.
pub fn render(text: &str, lead: Span<'static>, width: usize) -> Vec<Line<'static>> {
    let mut out = Vec::new();
    let mut lead = Some(lead);
    let mut blank_pending = false;
    for block in blocks(text, width) {
        match block {
            Block::Blank => blank_pending = !out.is_empty(),
            Block::Rows(rows) => {
                if std::mem::take(&mut blank_pending) {
                    out.push(Line::default());
                }
                for mut row in rows {
                    // The reply's bullet takes the place of the first indent.
                    if let Some(lead) = lead.take() {
                        row.first[0] = lead;
                    }
                    out.extend(wrap(row.first, row.rest, row.body, width));
                }
            }
        }
    }
    out
}

/// `line`, wrapped to `width` if it is wider. What it starts with is taken
/// for its lead: the first of several spans, else its leading spaces. Lines
/// after the first start under the text, behind spaces as wide as the lead
/// (or the lead itself when that is a code block's `│` bar).
pub fn wrap_line(line: Line<'_>, width: usize) -> Vec<Line<'static>> {
    let style = line.style;
    let mut spans: Vec<Span<'static>> = line
        .spans
        .into_iter()
        .map(|span| Span::styled(span.content.into_owned(), span.style))
        .collect();
    let fits = spans.iter().map(|span| span.content.width()).sum::<usize>() <= width;
    if fits || spans.is_empty() {
        return vec![Line::from(spans).style(style)];
    }
    let lead = if spans.len() > 1 {
        spans.remove(0)
    } else {
        let text = spans[0].content.to_string();
        let indent = text.len() - text.trim_start_matches(' ').len();
        let span_style = spans[0].style;
        spans[0] = Span::styled(text[indent..].to_owned(), span_style);
        Span::styled(text[..indent].to_owned(), span_style)
    };
    let rest = if lead.content.starts_with('│') {
        lead.clone()
    } else {
        Span::raw(" ".repeat(lead.content.width()))
    };
    let body = cells(&spans);
    wrap(vec![lead], vec![rest], body, width)
        .into_iter()
        .map(|line| line.style(style))
        .collect()
}

/// One piece of a reply.
enum Block {
    /// An empty line. Several in a row, and any at either end, draw as one or none.
    Blank,
    /// Lines that belong together.
    Rows(Vec<Row>),
}

/// One line before wrapping: what its first line starts with, what the lines
/// it wraps onto start with, and its text.
struct Row {
    first: Vec<Span<'static>>,
    rest: Vec<Span<'static>>,
    body: Vec<Cell>,
}

impl Row {
    /// A row whose wrapped lines start under its text.
    fn new(first: Vec<Span<'static>>, body: Vec<Cell>) -> Row {
        let width: usize = first.iter().map(|span| span.content.width()).sum();
        Row {
            first,
            rest: vec![Span::raw(" ".repeat(width))],
            body,
        }
    }

    /// A paragraph line: the indent, `more` spaces, then `text` with its marks.
    fn text(more: usize, text: &str, base: Style) -> Row {
        let lead = vec![Span::raw(INDENT), Span::raw(" ".repeat(more))];
        Row::new(lead, inline(text, base))
    }
}

/// Splits `text` into blocks, line by line. `width` is the room there is,
/// which only a table needs to know: its columns share it.
fn blocks(text: &str, width: usize) -> Vec<Block> {
    let dim = Style::new().dim();
    let lines: Vec<&str> = text.lines().collect();
    let mut out = Vec::new();
    let mut i = 0;
    while i < lines.len() {
        let line = lines[i];
        let trimmed = line.trim_start();
        let indent = line.len() - trimmed.len();

        // A code block runs to its closing fence, or to the end while it is
        // still streaming in. Its text is shown as it is, behind a dim bar.
        if let Some(fence) = fence_of(trimmed) {
            let bar = || vec![Span::raw(INDENT), Span::styled("│ ", dim)];
            // The language is a dim label over the code, unless it says nothing.
            let language = trimmed.trim_start_matches(['`', '~']).trim();
            let mut rows = Vec::new();
            if !matches!(language, "" | "text" | "txt" | "plaintext" | "plain") {
                rows.push(Row {
                    first: bar(),
                    rest: bar(),
                    body: styled(language, dim),
                });
            }
            i += 1;
            while i < lines.len() && !lines[i].trim_start().starts_with(fence) {
                rows.push(Row {
                    first: bar(),
                    rest: bar(),
                    body: styled(lines[i], Style::new()),
                });
                i += 1;
            }
            i += 1;
            // A code block stands apart from the text around it.
            out.extend([Block::Blank, Block::Rows(rows), Block::Blank]);
            continue;
        }

        if trimmed.is_empty() {
            out.push(Block::Blank);
        } else if let Some((level, title)) = heading(trimmed) {
            let style = match level {
                1 | 2 => Style::new().magenta().bold(),
                _ => Style::new().bold(),
            };
            // A heading stands apart from what is above it.
            out.push(Block::Blank);
            out.push(Block::Rows(vec![Row::text(0, title, style)]));
        } else if is_rule(trimmed) {
            let rule = Span::styled("─".repeat(RULE_WIDTH), dim);
            out.push(Block::Rows(vec![Row::new(
                vec![Span::raw(INDENT), rule],
                Vec::new(),
            )]));
        } else if trimmed.starts_with('|') {
            let start = i;
            while i < lines.len() && lines[i].trim_start().starts_with('|') {
                i += 1;
            }
            out.extend([
                Block::Blank,
                Block::Rows(table(&lines[start..i], width)),
                Block::Blank,
            ]);
            continue;
        } else if let Some(quoted) = trimmed.strip_prefix('>') {
            let bar = || vec![Span::raw(INDENT), Span::styled("▎ ", dim)];
            out.push(Block::Rows(vec![Row {
                first: bar(),
                rest: bar(),
                body: inline(quoted.trim_start(), Style::new().italic()),
            }]));
        } else if let Some((marker, item)) = list_item(trimmed) {
            let lead = vec![
                Span::raw(INDENT),
                Span::raw(" ".repeat(indent)),
                Span::styled(marker, dim),
            ];
            out.push(Block::Rows(vec![Row::new(
                lead,
                inline(item, Style::new()),
            )]));
        } else {
            out.push(Block::Rows(vec![Row::text(indent, trimmed, Style::new())]));
        }
        i += 1;
    }
    out
}

/// The fence a code block opens with (three or more `` ` `` or `~`), if
/// `line` opens one.
fn fence_of(line: &str) -> Option<&'static str> {
    ["```", "~~~"]
        .into_iter()
        .find(|fence| line.starts_with(fence))
}

/// `## Title` as its level and title.
fn heading(line: &str) -> Option<(usize, &str)> {
    let level = line.len() - line.trim_start_matches('#').len();
    let title = line[level..].strip_prefix(' ')?;
    (1..=6)
        .contains(&level)
        .then(|| (level, title.trim().trim_end_matches('#').trim_end()))
}

/// Whether `line` is a rule: three or more of `-`, `*` or `_` and nothing else.
fn is_rule(line: &str) -> bool {
    let marks: String = line.split_whitespace().collect();
    ['-', '*', '_']
        .iter()
        .any(|&mark| marks.len() >= 3 && marks.chars().all(|c| c == mark))
}

/// A list item as what to draw before it and its text: `• ` for a bullet,
/// the number for a numbered item, a box for a task.
fn list_item(line: &str) -> Option<(String, &str)> {
    if let Some(item) = ["- ", "* ", "+ "]
        .iter()
        .find_map(|bullet| line.strip_prefix(bullet))
    {
        let item = item.trim_start();
        let task = [("[ ] ", "☐ "), ("[x] ", "☑ "), ("[X] ", "☑ ")];
        let boxed = task
            .iter()
            .find_map(|(mark, shown)| Some((*shown, item.strip_prefix(mark)?)));
        return Some(match boxed {
            Some((shown, rest)) => (shown.to_owned(), rest),
            None => ("• ".to_owned(), item),
        });
    }
    let digits = line.len() - line.trim_start_matches(|c: char| c.is_ascii_digit()).len();
    let after = &line[digits..];
    let item = after
        .strip_prefix(". ")
        .or_else(|| after.strip_prefix(") "))?;
    (1..=9)
        .contains(&digits)
        .then(|| (format!("{}. ", &line[..digits]), item.trim_start()))
}

/// The narrowest a table's column is squeezed to.
const MIN_COLUMN_WIDTH: usize = 6;

/// A table drawn in `width` columns: its cells in columns as wide as their
/// widest cell, the header bold over a dim rule. When that is wider than the
/// room, the widest columns are narrowed and their cells wrap inside them, so
/// a row may take several lines but its columns stay in line.
fn table(lines: &[&str], width: usize) -> Vec<Row> {
    let dim = Style::new().dim();
    let is_separator = |line: &str| {
        let marks = line.trim().trim_matches('|');
        !marks.is_empty() && marks.chars().all(|c| matches!(c, '-' | ':' | '|' | ' '))
    };
    let has_header = lines.len() > 1 && is_separator(lines[1]);
    let rows: Vec<Vec<Vec<Cell>>> = lines
        .iter()
        .enumerate()
        .filter(|(i, line)| !(has_header && *i == 1) && !is_separator(line))
        .map(|(i, line)| {
            let style = if has_header && i == 0 {
                Style::new().bold()
            } else {
                Style::new()
            };
            let inner = line.trim().trim_start_matches('|').trim_end_matches('|');
            inner
                .split('|')
                .map(|cell| inline(cell.trim(), style))
                .collect()
        })
        .collect();
    let columns = rows.iter().map(Vec::len).max().unwrap_or(0);
    if columns == 0 {
        return Vec::new();
    }
    let mut widths: Vec<usize> = (0..columns)
        .map(|column| {
            let cells = rows.iter().filter_map(|row| row.get(column));
            cells
                .map(|cell| cells_width(cell))
                .max()
                .unwrap_or(0)
                .max(1)
        })
        .collect();
    // The indent and the ` │ ` between columns are not to give away.
    let room = width.saturating_sub(INDENT.len() + 3 * (columns - 1));
    while widths.iter().sum::<usize>() > room {
        let widest = (0..columns)
            .max_by_key(|&column| widths[column])
            .unwrap_or(0);
        if widths[widest] <= MIN_COLUMN_WIDTH {
            break;
        }
        widths[widest] -= 1;
    }

    let mut out = Vec::new();
    for (index, row) in rows.iter().enumerate() {
        // Each cell wrapped inside its column; the row is as tall as its tallest.
        let wrapped: Vec<Vec<Vec<Cell>>> = widths
            .iter()
            .enumerate()
            .map(|(column, &width)| {
                let cell = row.get(column).cloned().unwrap_or_default();
                wrap_cells(cell, width, width)
            })
            .collect();
        let height = wrapped.iter().map(Vec::len).max().unwrap_or(1);
        for line in 0..height {
            let mut body = Vec::new();
            for (column, &width) in widths.iter().enumerate() {
                if column > 0 {
                    body.extend(styled(" │ ", dim));
                }
                let cell = wrapped[column].get(line).map(Vec::as_slice);
                let cell = cell.unwrap_or_default();
                body.extend_from_slice(cell);
                // The last column needs no padding.
                if column + 1 < columns {
                    let pad = width.saturating_sub(cells_width(cell));
                    body.extend(styled(&" ".repeat(pad), Style::new()));
                }
            }
            out.push(Row::new(vec![Span::raw(INDENT)], body));
        }
        if has_header && index == 0 {
            let rule: Vec<String> = widths.iter().map(|width| "─".repeat(*width)).collect();
            out.push(Row::new(
                vec![Span::raw(INDENT)],
                styled(&rule.join("─┼─"), dim),
            ));
        }
    }
    out
}

/// How many columns `cells` take.
fn cells_width(cells: &[Cell]) -> usize {
    cells.iter().map(|(c, _)| c.width().unwrap_or(0)).sum()
}

/// `text` with every character in `style`.
fn styled(text: &str, style: Style) -> Vec<Cell> {
    text.chars().map(|c| (c, style)).collect()
}

/// The characters of `spans`, each with its span's style.
fn cells(spans: &[Span<'_>]) -> Vec<Cell> {
    let cell = |span: &Span<'_>| styled(&span.content, span.style);
    spans.iter().flat_map(cell).collect()
}

/// `text` with its inline marks applied over `base` and taken out:
/// `` `code` `` cyan, `**bold**`, `*italic*`, and `[text](url)` underlined
/// with the address dim after it. A mark that is never closed, as in a reply
/// still streaming in, is shown as it is. `_` is left alone: it is in too
/// many names.
fn inline(text: &str, base: Style) -> Vec<Cell> {
    let chars: Vec<char> = text.chars().collect();
    let find = |from: usize, mark: &[char]| {
        (from..chars.len().saturating_sub(mark.len() - 1))
            .find(|&at| chars[at..at + mark.len()] == *mark)
    };
    let mut out = Vec::new();
    let mut i = 0;
    while i < chars.len() {
        let c = chars[i];
        let next = chars.get(i + 1).copied();
        match c {
            '\\' if next.is_some_and(|n| n.is_ascii_punctuation()) => {
                out.push((chars[i + 1], base));
                i += 2;
            }
            '`' => match find(i + 1, &['`']) {
                Some(end) if end > i + 1 => {
                    let code: String = chars[i + 1..end].iter().collect();
                    out.extend(styled(&code, base.cyan()));
                    i = end + 1;
                }
                _ => {
                    out.push((c, base));
                    i += 1;
                }
            },
            '*' if next == Some('*') => match find(i + 2, &['*', '*']) {
                Some(end) if end > i + 2 => {
                    let bold: String = chars[i + 2..end].iter().collect();
                    out.extend(inline(&bold, base.add_modifier(Modifier::BOLD)));
                    i = end + 2;
                }
                _ => {
                    out.extend([(c, base), (c, base)]);
                    i += 2;
                }
            },
            // `*` opens italics only against a word, so `2 * 3` stays as it is.
            '*' if next.is_some_and(|n| !n.is_whitespace()) => match find(i + 1, &['*']) {
                Some(end) if end > i + 1 && !chars[end - 1].is_whitespace() => {
                    let italic: String = chars[i + 1..end].iter().collect();
                    out.extend(inline(&italic, base.add_modifier(Modifier::ITALIC)));
                    i = end + 1;
                }
                _ => {
                    out.push((c, base));
                    i += 1;
                }
            },
            '[' => {
                let link = find(i + 1, &[']', '(']).and_then(|middle| {
                    let end = find(middle + 2, &[')'])?;
                    Some((middle, end))
                });
                match link {
                    Some((middle, end)) if middle > i + 1 => {
                        let label: String = chars[i + 1..middle].iter().collect();
                        let url: String = chars[middle + 2..end].iter().collect();
                        out.extend(inline(&label, base.add_modifier(Modifier::UNDERLINED)));
                        if url != label && !url.is_empty() {
                            out.extend(styled(&format!(" ({url})"), base.dim()));
                        }
                        i = end + 1;
                    }
                    _ => {
                        out.push((c, base));
                        i += 1;
                    }
                }
            }
            _ => {
                out.push((c, base));
                i += 1;
            }
        }
    }
    out
}

/// `body` as lines no wider than `width`: the first behind `first`, the
/// others behind `rest` (see [`wrap_cells`] for where they break).
fn wrap(
    first: Vec<Span<'static>>,
    rest: Vec<Span<'static>>,
    body: Vec<Cell>,
    width: usize,
) -> Vec<Line<'static>> {
    let span_width = |spans: &[Span<'_>]| spans.iter().map(|s| s.content.width()).sum::<usize>();
    // With too little room the indent goes, rather than the text.
    let rest = if width < span_width(&rest) + MIN_TEXT_WIDTH {
        Vec::new()
    } else {
        rest
    };
    let room_first = width.saturating_sub(span_width(&first));
    let room_rest = width.saturating_sub(span_width(&rest));
    wrap_cells(body, room_first, room_rest)
        .into_iter()
        .enumerate()
        .map(|(index, cells)| {
            let mut spans = if index == 0 {
                first.clone()
            } else {
                rest.clone()
            };
            spans.extend(spans_of(&cells));
            Line::from(spans)
        })
        .collect()
}

/// `body` cut into lines: the first at most `room_first` columns wide, the
/// others `room_rest`. Lines break at spaces, which are dropped there; a
/// word wider than a line is cut. The spaces the first line begins with are
/// kept, so code keeps its indentation. There is always at least one line.
fn wrap_cells(body: Vec<Cell>, room_first: usize, room_rest: usize) -> Vec<Vec<Cell>> {
    let (room_first, room_rest) = (room_first.max(1), room_rest.max(1));
    let mut lines: Vec<Vec<Cell>> = Vec::new();
    let mut current: Vec<Cell> = Vec::new();
    let mut current_width = 0;
    // Where `current` may break: just after its last space.
    let mut last_space = None;
    for (c, style) in body {
        let char_width = c.width().unwrap_or(0);
        let room = if lines.is_empty() {
            room_first
        } else {
            room_rest
        };
        if current_width + char_width > room {
            if c == ' ' {
                lines.push(std::mem::take(&mut current));
                (current_width, last_space) = (0, None);
                continue;
            }
            match last_space.take() {
                Some(at) => {
                    let word: Vec<Cell> = current.split_off(at + 1);
                    while current.last().is_some_and(|(c, _)| *c == ' ') {
                        current.pop();
                    }
                    lines.push(std::mem::replace(&mut current, word));
                    current_width = cells_width(&current);
                    // A word that fills a line by itself is cut.
                    if current_width + char_width > room_rest {
                        lines.push(std::mem::take(&mut current));
                        current_width = 0;
                    }
                }
                None => {
                    lines.push(std::mem::take(&mut current));
                    current_width = 0;
                }
            }
        }
        // A line that a break began starts at its first word.
        if c == ' ' && current.is_empty() && !lines.is_empty() {
            continue;
        }
        if c == ' ' {
            last_space = Some(current.len());
        }
        current.push((c, style));
        current_width += char_width;
    }
    lines.push(current);
    lines
}

/// `cells` as spans, one per run of the same style.
fn spans_of(cells: &[Cell]) -> Vec<Span<'static>> {
    let mut spans: Vec<Span<'static>> = Vec::new();
    let mut run = String::new();
    let mut run_style = Style::new();
    for &(c, style) in cells {
        if style != run_style && !run.is_empty() {
            spans.push(Span::styled(std::mem::take(&mut run), run_style));
        }
        run_style = style;
        run.push(c);
    }
    if !run.is_empty() {
        spans.push(Span::styled(run, run_style));
    }
    spans
}
