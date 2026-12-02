//! Rendering. Everything here reads [`App`] and draws; nothing mutates state.
//!
//! Colors come only from the 16 ANSI colors and no background is ever set, so
//! the screen follows the user's terminal theme, light or dark. One accent per
//! role: cyan is the user and the input box, magenta the model and its tools,
//! yellow anything waiting on the user, red errors, green success. Everything
//! secondary is dim.

use std::time::Duration;

use loops_core::{
    Message, Role, ToolCall,
    agent::{DECLINED, DECLINED_NOBODY_TO_ASK},
    backend::Provider,
    lmstudio::{ModelInfo, ModelState},
    session::{SessionSummary, relative_time, unix_now},
};
use ratatui::{
    Frame,
    layout::{Constraint, Layout, Rect},
    style::{Color, Modifier, Style, Stylize},
    text::{Line, Span},
    widgets::{Block, BorderType, Clear, List, ListItem, ListState, Padding, Paragraph, Wrap},
};
use serde_json::Value;

use crate::{
    app::{
        App, Command, LOGIN_PROVIDERS, LoginStep, Mode, ModelStatus, PermissionOption, ReplyEnd,
        ToolOutcome, Usage,
    },
    markdown, torus,
};

/// Braille spinner frames, advanced by `AppEvent::Tick`.
const SPINNER: [&str; 10] = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"];

/// Footer of the model picker.
const PICKER_HINT: &str = " ↑↓ move · Enter select · Esc close ";

/// Footer of the permission prompt.
const PERMISSION_HINT: &str = " ↑↓ move   Enter select   Esc cancel turn ";

/// Drawn on the transcript's bottom row while it is scrolled up and a turn
/// is still writing below.
const NEW_OUTPUT: &str = "↓ new output (End)";

/// The selected row of a list: the picker's row, the prompt's option.
const HIGHLIGHT: Style = Style::new().add_modifier(Modifier::REVERSED);

/// Most characters of a `bash` command shown on its tool line.
const COMMAND_CHARS: usize = 72;

/// Height of the bottom area holding the input box: one line and its border.
const INPUT_HEIGHT: u16 = 3;

/// The most rows of text the input box grows to; past that it scrolls.
const INPUT_MAX_ROWS: u16 = 10;

/// Height of the bottom area while the permission prompt replaces the input
/// box: one row per option and the border.
const PERMISSION_HEIGHT: u16 = PermissionOption::ALL.len() as u16 + 2;

/// Height of the banner: two lines and the border.
const BANNER_HEIGHT: u16 = 4;

/// The splash needs this much room under the banner (and the harness lines
/// there), or the transcript draws as usual.
const SPLASH_MIN_WIDTH: u16 = 24;
const SPLASH_MIN_HEIGHT: u16 = 10;

/// Widest the splash torus is drawn.
const SPLASH_MAX_WIDTH: u16 = 90;

/// The dim line under the splash torus.
const SPLASH_HINT: &str = "/connect or /login to add models · /model to pick one · type to begin";

/// Lines of command output kept from each end while it is folded (see
/// [`fold_output`]).
const OUTPUT_KEEP: usize = 4;

/// Indent of a message's later lines, under the text after its prefix.
const INDENT: &str = "  ";

/// Draws one full frame: the transcript (under the banner while the chat is
/// new), the input box, or the permission prompt in its place while one is
/// open, and the status bar on the bottom row. The model picker and the
/// session list are drawn on top of the transcript when open.
pub fn draw(frame: &mut Frame, app: &App) {
    let bottom_height = match app.mode {
        Mode::Permission { .. } => PERMISSION_HEIGHT,
        _ => input_height(app, frame.area()),
    };
    let [transcript, bottom, status] = Layout::vertical([
        Constraint::Fill(1),
        Constraint::Length(bottom_height),
        Constraint::Length(1),
    ])
    .areas(frame.area());

    // The transcript area shrinks with the taller prompt, and the transcript
    // pins its last line to its own bottom row, so the tool line and the
    // preview of the change being asked about stay in view above the prompt.
    draw_transcript(frame, transcript, app);
    draw_status(frame, status, app);

    match &app.mode {
        Mode::Normal => {
            draw_input(frame, bottom, app);
            if let Some(selected) = app.suggestion {
                draw_suggestions(frame, transcript, &app.suggestions(), selected);
            }
        }
        Mode::Picker { models, selected } => {
            draw_input(frame, bottom, app);
            let places: Vec<(String, String)> = models
                .iter()
                .map(|m| (where_label(app, m), via_label(app, m)))
                .collect();
            // The model turns go to, which need not be one in memory: a
            // server keeps the last one loaded for a while after a switch.
            let in_use = match &app.model_status {
                ModelStatus::Ready(id) | ModelStatus::Busy(id) => Some(id.as_str()),
                _ => None,
            };
            draw_picker(frame, transcript, models, *selected, &places, in_use);
        }
        Mode::Sessions { entries, selected } => {
            draw_input(frame, bottom, app);
            draw_sessions(frame, transcript, entries, *selected, unix_now());
        }
        Mode::Confirm { models, selected } => {
            draw_input(frame, bottom, app);
            draw_confirm(frame, transcript, &models[*selected]);
        }
        Mode::Permission {
            name,
            scope,
            selected,
            ..
        } => {
            draw_permission_prompt(frame, bottom, name, scope, *selected);
        }
        Mode::Login(LoginStep::Provider { selected }) => {
            draw_input(frame, bottom, app);
            draw_login_providers(frame, transcript, *selected);
        }
        Mode::Login(LoginStep::Key { .. } | LoginStep::Address { .. }) => {
            draw_input(frame, bottom, app);
        }
    }
}

/// A bordered box with rounded corners, the one box style used everywhere.
/// How tall the input box is: its borders and a row for every line of the
/// message as it wraps, from one up to [`INPUT_MAX_ROWS`] and never more
/// than half the screen.
fn input_height(app: &App, screen: Rect) -> u16 {
    // Borders, and a column of padding each side.
    let inner = usize::from(screen.width.saturating_sub(4)).max(1);
    // Close enough to how the box wraps: a row short only makes it scroll.
    let rows: usize = app
        .input
        .lines()
        .iter()
        .map(|line| Line::raw(line.as_str()).width().div_ceil(inner).max(1))
        .sum();
    let most = INPUT_MAX_ROWS.min(screen.height / 2).max(1);
    let rows = u16::try_from(rows).unwrap_or(u16::MAX).clamp(1, most);
    rows + (INPUT_HEIGHT - 1)
}

fn rounded() -> Block<'static> {
    Block::bordered().border_type(BorderType::Rounded)
}

/// The status bar: the model chip, how full the context window is, then key
/// hints, separated by dim dots. When the row is too narrow the hints go
/// first, then the chip falls back to the short model id, then the context.
fn draw_status(frame: &mut Frame, area: Rect, app: &App) {
    let waiting = matches!(app.mode, Mode::Permission { .. });
    let context = context_span(app.usage, app.context_length);
    let place = match &app.model_status {
        ModelStatus::Ready(id) | ModelStatus::Busy(id) => app.server_of_listed(id),
        _ => None,
    };
    let mut hints: Vec<&'static str> = Vec::new();
    if app.busy() {
        hints.push("Esc cancel");
    }
    hints.push("/help");

    let line = |short: bool, hints: &[&'static str], with_context: bool| -> Line<'static> {
        let separator = || Span::styled(" · ", Style::new().dim());
        let mut spans = vec![
            Span::raw(" "),
            chip_span(
                &app.model_status,
                app.spinner,
                short,
                waiting,
                app.compacting(),
            ),
        ];
        // Where a model on another machine runs; first to go when tight.
        if let Some(place) = place.as_ref().filter(|_| !short) {
            spans.extend([separator(), Span::styled(place.clone(), Style::new().dim())]);
        }
        if let Some(context) = context.as_ref().filter(|_| with_context) {
            spans.extend([separator(), context.clone()]);
        }
        for hint in hints {
            spans.extend([separator(), Span::styled(*hint, Style::new().dim())]);
        }
        Line::from(spans)
    };

    // Most to least complete; the first that fits wins.
    let room = usize::from(area.width);
    let mut tries: Vec<Line> = (0..=hints.len())
        .rev()
        .map(|kept| line(false, &hints[..kept], true))
        .collect();
    tries.extend([line(true, &[], true), line(true, &[], false)]);
    let last = tries.len() - 1;
    let fits = tries
        .into_iter()
        .enumerate()
        .find(|(i, line)| line.width() <= room || *i == last)
        .map(|(_, line)| line);
    if let Some(line) = fits {
        frame.render_widget(line, area);
    }
}

/// The model status as one styled span, with the short id when `short`.
/// `waiting`: a turn is paused on the user's answer to a permission prompt.
/// `compacting`: the model is busy writing a `/compact` summary, not a reply.
fn chip_span(
    status: &ModelStatus,
    spinner: usize,
    short: bool,
    waiting: bool,
    compacting: bool,
) -> Span<'static> {
    let frame = SPINNER[spinner % SPINNER.len()];
    let (text, style) = match status {
        ModelStatus::Busy(id) if compacting => (
            format!("{frame} {} compacting…", display_id(id, short)),
            Style::new().magenta(),
        ),
        ModelStatus::Busy(id) if waiting => (
            format!("{} waiting for you", display_id(id, short)),
            Style::new().yellow(),
        ),
        ModelStatus::Busy(id) => (
            format!("{frame} {} replying", display_id(id, short)),
            Style::new().magenta(),
        ),
        ModelStatus::Ready(id) => (format!("{} ✓", display_id(id, short)), Style::new().green()),
        ModelStatus::Loading(id) => (
            format!("{frame} loading {}", display_id(id, short)),
            Style::new().yellow(),
        ),
        ModelStatus::Unloading(id) => (
            format!("{frame} unloading {}", display_id(id, short)),
            Style::new().yellow(),
        ),
        ModelStatus::Starting => ("starting lm studio…".to_owned(), Style::new().dim()),
        ModelStatus::NoModel => ("no model".to_owned(), Style::new().dim()),
        ModelStatus::Error(msg) => (format!("error: {msg}"), Style::new().red()),
    };
    Span::styled(text, style)
}

/// `ctx 19%`: the last request's tokens over the loaded model's window, dim
/// while there is room, yellow from 80%, red from 95%. `None` when either is
/// unknown (nothing sent yet, or no model).
fn context_span(usage: Option<Usage>, window: Option<u64>) -> Option<Span<'static>> {
    let used = usage.map(|u| u.prompt_tokens + u.completion_tokens)?;
    let window = window.filter(|&w| w > 0)?;
    // Rounded to the nearest percent, as `/context` does.
    let percent = (used * 100 + window / 2) / window;
    let style = match percent {
        95.. => Style::new().red(),
        80.. => Style::new().yellow(),
        _ => Style::new().dim(),
    };
    Some(Span::styled(format!("ctx {percent}%"), style))
}

/// `publisher/name` as is, or just `name` when `short`.
fn display_id(id: &str, short: bool) -> &str {
    if short {
        id.rsplit('/').next().unwrap_or(id)
    } else {
        id
    }
}

/// Whether the chat is new: nobody has said anything yet. Harness lines
/// (a startup notice, `/help`) do not count, so the banner stays over them.
fn shows_banner(app: &App) -> bool {
    !app.conversation
        .messages()
        .iter()
        .any(|m| matches!(m.role, Role::User | Role::Assistant))
}

/// The banner (while the chat is new) over the splash, if there is room for
/// it; otherwise the message history, wrapped and pinned to the bottom unless
/// scrolled up.
fn draw_transcript(frame: &mut Frame, area: Rect, app: &App) {
    let mut area = area;
    if shows_banner(app) {
        // One blank row between the banner and what follows.
        let [banner, _, rest] = Layout::vertical([
            Constraint::Length(BANNER_HEIGHT),
            Constraint::Length(1),
            Constraint::Fill(1),
        ])
        .areas(area);
        draw_banner(frame, banner, app);
        if draw_splash(frame, rest, app) {
            return;
        }
        area = rest;
    }
    if area.height == 0 {
        return;
    }

    // The lines come wrapped to the width already (see `transcript_lines`).
    let paragraph =
        Paragraph::new(transcript_lines(app, usize::from(area.width))).wrap(Wrap { trim: false });
    // Pin the last wrapped line to the bottom row, then back off by however
    // far the user scrolled up, but never past the first line. Recomputed every
    // frame from the content, so a resize or new output needs no bookkeeping.
    let overflow = paragraph
        .line_count(area.width)
        .saturating_sub(usize::from(area.height));
    let scrolled = app.scroll_up.min(overflow);
    let offset = u16::try_from(overflow - scrolled).unwrap_or(u16::MAX);
    frame.render_widget(paragraph.scroll((offset, 0)), area);

    if scrolled > 0 && app.busy() {
        let bottom_row = Rect {
            y: area.bottom() - 1,
            height: 1,
            ..area
        };
        frame.render_widget(Line::from(NEW_OUTPUT.dim()).right_aligned(), bottom_row);
    }
}

/// The rounded box at the top of a new chat: name and version, then where
/// loops works, which model is loaded, and how to get help.
fn draw_banner(frame: &mut Frame, area: Rect, app: &App) {
    let model = match &app.model_status {
        ModelStatus::Ready(id) | ModelStatus::Busy(id) => id.as_str(),
        _ => "no model",
    };
    let lines = vec![
        Line::from(vec![
            "loops".cyan().bold(),
            Span::raw("  "),
            Span::styled(concat!("v", env!("CARGO_PKG_VERSION")), Style::new().dim()),
        ]),
        Line::styled(
            format!("{} · {model} · /help for commands", app.cwd.display()),
            Style::new().dim(),
        ),
    ];
    // Dim, so the banner sits back and the input box is the brightest frame.
    let block = rounded()
        .border_style(Style::new().dim())
        .padding(Padding::new(2, 1, 0, 0));
    frame.render_widget(Paragraph::new(lines).block(block), area);
}

/// The splash under the banner of a new chat: any harness lines at the top,
/// then a spinning torus (turned by `app.torus_angle`) and a dim hint,
/// centered in the room left. Returns false, drawing nothing, when there is
/// not room for it, so the transcript draws as usual.
fn draw_splash(frame: &mut Frame, area: Rect, app: &App) -> bool {
    if area.width < SPLASH_MIN_WIDTH || area.height < SPLASH_MIN_HEIGHT {
        return false;
    }
    let notes =
        Paragraph::new(transcript_lines(app, usize::from(area.width))).wrap(Wrap { trim: false });
    let used = u16::try_from(notes.line_count(area.width)).unwrap_or(u16::MAX);
    let [notes_area, rest] =
        Layout::vertical([Constraint::Length(used), Constraint::Fill(1)]).areas(area);
    if rest.height < SPLASH_MIN_HEIGHT {
        return false;
    }
    frame.render_widget(notes, notes_area);

    // Twice as wide as tall looks round in terminal cells.
    let width = rest
        .width
        .min(rest.height.saturating_mul(2))
        .min(SPLASH_MAX_WIDTH);
    let height = (rest.height - 2).min(width / 2);
    let hint = rest.width >= u16::try_from(SPLASH_HINT.chars().count()).unwrap_or(u16::MAX);
    let block = height + u16::from(hint);
    // Round the top margin up, so a spare row parts it from the lines above.
    let top = rest.y + (rest.height - block).div_ceil(2);
    let torus_area = Rect {
        x: rest.x + (rest.width - width) / 2,
        y: top,
        width,
        height,
    };
    let (a, b) = app.torus_angle;
    frame.render_widget(
        Paragraph::new(torus_lines(torus::frame(a, b, width, height))),
        torus_area,
    );
    if hint {
        let hint_row = Rect {
            y: top + height,
            height: 1,
            ..rest
        };
        frame.render_widget(Line::from(SPLASH_HINT.dim()).centered(), hint_row);
    }
    true
}

/// Torus rows in cyan, the darkest four shades dim so it has depth.
fn torus_lines(rows: Vec<String>) -> Vec<Line<'static>> {
    let bright = Style::new().cyan();
    let dark = bright.dim();
    rows.into_iter()
        .map(|row| {
            let mut spans = Vec::new();
            let mut run = String::new();
            let mut run_style = Style::new();
            for c in row.chars() {
                let style = if c == ' ' {
                    Style::new()
                } else if torus::SHADES[..4].contains(c) {
                    dark
                } else {
                    bright
                };
                if style != run_style && !run.is_empty() {
                    spans.push(Span::styled(std::mem::take(&mut run), run_style));
                }
                run_style = style;
                run.push(c);
            }
            spans.push(Span::styled(run, run_style));
            Line::from(spans)
        })
        .collect()
}

/// Every drawn message, oldest first, wrapped to `width` columns, with a
/// blank line between messages. The replies of one turn (split by tool
/// rounds) read as one message: only the first gets the bullet, and a blank
/// line parts them only where text follows tool calls.
fn transcript_lines(app: &App, width: usize) -> Vec<Line<'static>> {
    let mut lines: Vec<Line<'static>> = Vec::new();
    // The role of the last message drawn; tool results and system prompts are not.
    let mut previous = None;
    // Whether the last message drawn ended in tool calls.
    let mut after_tools = false;
    for (index, message) in app.conversation.messages().iter().enumerate() {
        let continues = message.role == Role::Assistant && previous == Some(Role::Assistant);
        let block = message_lines(app, index, message, continues, width);
        if block.is_empty() {
            continue;
        }
        let text_after_tools = after_tools && !message.content.trim().is_empty();
        if previous.is_some() && (!continues || text_after_tools) {
            lines.push(Line::default());
        }
        lines.extend(
            block
                .into_iter()
                .flat_map(|line| markdown::wrap_line(line, width)),
        );
        previous = Some(message.role);
        after_tools = message.role == Role::Assistant && !message.tool_calls.is_empty();
    }
    lines
}

/// One message as display lines. `continues`: an assistant message that
/// carries on the reply above it. Tool results and system prompts are not
/// drawn: a call's `⎿` line sums its result up.
fn message_lines<'a>(
    app: &'a App,
    index: usize,
    message: &'a Message,
    continues: bool,
    width: usize,
) -> Vec<Line<'a>> {
    match message.role {
        Role::User => prefixed(
            &message.content,
            Span::styled("❯ ", Style::new().cyan().bold()),
            Style::new().bold(),
        ),
        Role::Harness => {
            let style = if message.content.starts_with("error:") {
                Style::new().red()
            } else {
                Style::new().dim()
            };
            prefixed(
                &message.content,
                Span::styled("loops › ", Style::new().dim()),
                style,
            )
        }
        Role::Assistant => assistant_lines(app, index, message, continues, width),
        Role::Tool | Role::System => Vec::new(),
    }
}

/// `text` in `style`, `prefix` before its first line and [`INDENT`] before the rest.
fn prefixed<'a>(text: &'a str, prefix: Span<'static>, style: Style) -> Vec<Line<'a>> {
    text.lines()
        .enumerate()
        .map(|(i, line)| {
            let lead = if i == 0 {
                prefix.clone()
            } else {
                Span::raw(INDENT)
            };
            Line::from(vec![lead, Span::styled(line, style)])
        })
        .collect()
}

/// A reply: its text as Markdown after a magenta `●` (none when it
/// `continues` the one above), or a dim spinner and `thinking…` while the
/// model has said nothing yet; its tool calls, a blank line under any text;
/// then how it ended, if that needs saying.
fn assistant_lines<'a>(
    app: &'a App,
    index: usize,
    message: &'a Message,
    continues: bool,
    width: usize,
) -> Vec<Line<'a>> {
    let dim = Style::new().dim();
    let lead = if continues {
        Span::raw(INDENT)
    } else {
        Span::styled("● ", Style::new().magenta())
    };
    let mut lines = markdown::render(&message.content, lead.clone(), width);

    let end = app.reply_ends.get(&index);
    if end == Some(&ReplyEnd::Empty) {
        let lead = if continues { INDENT } else { "● " };
        return vec![Line::styled(format!("{lead}(empty reply)"), dim)];
    }
    if lines.is_empty() {
        match app.waiting_reply() {
            Some((reply, waited)) if reply == index => {
                lines.push(thinking_line(app.spinner, waited));
            }
            // A reply with no text at all still shows its bullet, unless
            // its tool calls stand in for it.
            _ if !continues && message.tool_calls.is_empty() => lines.push(Line::from(lead)),
            _ => {}
        }
    }
    if !lines.is_empty() && !message.tool_calls.is_empty() {
        lines.push(Line::default());
    }
    for call in &message.tool_calls {
        lines.extend(tool_lines(app, call));
    }

    if end == Some(&ReplyEnd::Cancelled) {
        let marker = if message.content.is_empty() {
            "[cancelled]"
        } else {
            " [cancelled]"
        };
        match lines.last_mut() {
            Some(last) => last.push_span(Span::styled(marker, dim)),
            None => lines.push(Line::from(vec![
                Span::raw(INDENT),
                Span::styled(marker, dim),
            ])),
        }
    }
    lines
}

/// `⠋ thinking… 3s`, all dim; the spinner stands where the bullet goes. The
/// seconds show from the first whole one, so a quick reply does not flash `0s`.
fn thinking_line(spinner: usize, waited: Duration) -> Line<'static> {
    let frame = SPINNER[spinner % SPINNER.len()];
    let secs = waited.as_secs();
    let elapsed = match secs {
        0 => String::new(),
        1..60 => format!(" {secs}s"),
        _ => format!(" {}m {}s", secs / 60, secs % 60),
    };
    Line::styled(format!("{frame} thinking…{elapsed}"), Style::new().dim())
}

/// One tool call, indented under its reply. A call that went well and has
/// nothing more to show is one line, `● read_file(notes.txt)  31 lines`, the
/// bullet and name magenta and the result dim. Otherwise `● name(args)`, then
/// `⎿` and how it went, then the preview of the change it asked permission
/// for, if any, then a command's output (dim, folded unless
/// [`App::full_output`]).
fn tool_lines(app: &App, call: &ToolCall) -> Vec<Line<'static>> {
    let magenta = Style::new().magenta();
    let dim = Style::new().dim();
    let (arguments, whole) = call_arguments(&call.arguments);
    // The bullet is one span with its indent, so a long call wraps under its name.
    let mut head = vec![
        Span::styled(format!("{INDENT}● "), magenta),
        Span::styled(call.name.clone(), magenta),
        Span::raw(format!("({arguments})")),
    ];
    let outcome = app.tool_outcomes.get(&call.id);
    let mut detail = Vec::new();
    if let Some(preview) = app.tool_previews.get(&call.id) {
        // A command the line above shows in full is not said twice.
        let repeated = whole && preview.starts_with("$ ");
        let shown: Vec<&str> = preview.lines().skip(usize::from(repeated)).collect();
        detail.extend(preview_lines(&shown.join("\n"), "      "));
    }
    if let Some(output) = app.tool_outputs.get(&call.id) {
        detail.extend(
            output_lines(output, app.full_output)
                .into_iter()
                .map(|line| Line::styled(format!("      {line}"), dim)),
        );
    }
    if let Some(outcome) = outcome
        && !outcome.is_error
        && detail.is_empty()
    {
        head.push(Span::styled(format!("  {}", outcome.summary), dim));
        return vec![Line::from(head)];
    }
    let awaiting = matches!(&app.mode, Mode::Permission { id, .. } if *id == call.id);
    let mut lines = vec![
        Line::from(head),
        outcome_line(outcome, app.spinner, awaiting),
    ];
    lines.extend(detail);
    lines
}

/// The lines of a `bash` result drawn under its outcome: all but the first
/// (`exit code: N`, which the summary already gives), through [`fold_output`].
pub fn output_lines(output: &str, full: bool) -> Vec<String> {
    let body: Vec<&str> = output.lines().skip(1).collect();
    fold_output(&body, full)
}

/// `lines` as drawn: all of them when `full` or when they are few; otherwise
/// the first and last [`OUTPUT_KEEP`] with `… N lines omitted …` between.
/// The tool already caps what it returns, so `full` needs no cap of its own.
fn fold_output(lines: &[&str], full: bool) -> Vec<String> {
    if full || lines.len() <= 2 * OUTPUT_KEEP {
        return lines.iter().map(|&line| line.to_owned()).collect();
    }
    let omitted = lines.len() - 2 * OUTPUT_KEEP;
    let head = lines[..OUTPUT_KEEP].iter();
    let tail = lines[lines.len() - OUTPUT_KEEP..].iter();
    head.map(|&line| line.to_owned())
        .chain([format!("… {omitted} lines omitted …")])
        .chain(tail.map(|&line| line.to_owned()))
        .collect()
}

/// `    ⎿ 31 lines`: dim when it worked, yellow if the user said no, red
/// `error: …` (first line only) if it failed. With no outcome yet: yellow
/// `waiting for your answer` while the call is the one being asked about
/// (`awaiting`), else a dim spinner and `running`.
fn outcome_line(outcome: Option<&ToolOutcome>, spinner: usize, awaiting: bool) -> Line<'static> {
    let (text, style) = match outcome {
        None if awaiting => ("waiting for your answer".to_owned(), Style::new().yellow()),
        None => (
            format!("{} running", SPINNER[spinner % SPINNER.len()]),
            Style::new().dim(),
        ),
        Some(outcome) if is_declined(outcome) => (outcome.summary.clone(), Style::new().yellow()),
        Some(outcome) if outcome.is_error => {
            let error = outcome.summary.lines().next().unwrap_or_default();
            (format!("error: {error}"), Style::new().red())
        }
        Some(outcome) => (outcome.summary.clone(), Style::new().dim()),
    };
    // Two spans, so a long outcome wraps under its text.
    Line::from(vec![
        Span::styled("    ⎿ ", style),
        Span::styled(text, style),
    ])
}

/// Whether the call was declined rather than failed. The agent marks both as
/// errors; only the summary tells them apart.
fn is_declined(outcome: &ToolOutcome) -> bool {
    outcome.is_error && [DECLINED, DECLINED_NOBODY_TO_ASK].contains(&outcome.summary.as_str())
}

/// A tool's preview of a change, one line per line, each after `indent`:
/// `- ` lines (taken out) red, `+ ` lines (put in) green, the rest (the
/// heading, a `…` note) dim.
fn preview_lines(preview: &str, indent: &str) -> Vec<Line<'static>> {
    preview
        .lines()
        .map(|line| {
            let style = if line.starts_with("- ") {
                Style::new().red()
            } else if line.starts_with("+ ") {
                Style::new().green()
            } else {
                Style::new().dim()
            };
            Line::styled(format!("{indent}{line}"), style)
        })
        .collect()
}

/// A call's arguments for display, and whether that is all of them. A
/// search (`grep`) shows its pattern, then its path and glob if it has them.
/// A call that names a `path` shows just that, unquoted (`notes.txt`): the rest of
/// an edit or write is in its preview, and would flood the line. A `command`
/// (`bash`) shows just that too, as typed but on one line and cut after
/// [`COMMAND_CHARS`] characters; the preview has all of it. Otherwise the
/// values of the JSON object, as JSON, comma-separated. Anything else is
/// shown as it came.
fn call_arguments(arguments: &str) -> (String, bool) {
    match serde_json::from_str::<Value>(arguments) {
        // A search shows what it looks for, then where: `"TODO", src, *.rs`.
        Ok(Value::Object(map)) if map.get("pattern").is_some_and(Value::is_string) => {
            let text = |key: &str| map.get(key).and_then(Value::as_str);
            let mut shown = vec![format!("{:?}", text("pattern").unwrap_or_default())];
            shown.extend(text("path").filter(|path| *path != ".").map(str::to_owned));
            shown.extend(text("glob").map(str::to_owned));
            (shown.join(", "), false)
        }
        Ok(Value::Object(map)) => match (map.get("path"), map.get("command")) {
            (Some(Value::String(path)), _) => (path.clone(), false),
            (Some(path), _) => (path.to_string(), false),
            (None, Some(Value::String(command))) => {
                let one_line = command.split_whitespace().collect::<Vec<_>>().join(" ");
                if one_line.chars().count() > COMMAND_CHARS {
                    let cut: String = one_line.chars().take(COMMAND_CHARS).collect();
                    (format!("{cut}…"), false)
                } else {
                    let whole = !command.trim().contains('\n');
                    (one_line, whole)
                }
            }
            _ => {
                let values: Vec<String> = map.values().map(Value::to_string).collect();
                (values.join(", "), false)
            }
        },
        _ => (arguments.to_owned(), false),
    }
}

/// The input box: rounded, ` ❯ ` in its top border, `Message loops…` while
/// empty (the text area's placeholder). Its color tells the state at a glance:
/// red after a model error, magenta while the model replies (or compacts),
/// cyan otherwise. While `/login` takes a key or `/connect` an address, the
/// title names what to type (the text area masks a key, and says how in its
/// placeholder).
/// (The permission prompt, which takes its place, is yellow.)
fn draw_input(frame: &mut Frame, area: Rect, app: &App) {
    let color = match app.model_status {
        // Closed to typing while `/connect` waits for an answer.
        _ if app.connecting() => Color::DarkGray,
        ModelStatus::Error(_) => Color::Red,
        ModelStatus::Busy(_) => Color::Magenta,
        _ => Color::Cyan,
    };
    let title = match app.mode {
        _ if app.connecting() => " connecting… ".to_owned(),
        Mode::Login(LoginStep::Key { .. }) => format!(" {} API key ", LOGIN_PROVIDERS[0]),
        Mode::Login(LoginStep::Address { .. }) => " server address ".to_owned(),
        _ => " ❯ ".to_owned(),
    };
    let block = rounded()
        .border_style(Style::new().fg(color))
        .title(Span::styled(title, Style::new().fg(color).bold()))
        .padding(Padding::horizontal(1));
    let inner = block.inner(area);
    frame.render_widget(block, area);
    frame.render_widget(&app.input, inner);
}

/// The most rows the command list shows at once: all the commands where
/// the screen has room. On a shorter screen it scrolls.
const SUGGESTION_ROWS: usize = 16;

/// The keys of the command list, in its bottom border.
const SUGGESTION_HINT: &str = " ↑↓ move · Tab complete · Enter run · Esc close ";

/// The command list, shown while a `/command` is typed: one row per command
/// that fits what is typed, `/name [args]` then what it does (dim), the
/// `selected` row reversed. It sits on the input box's top-left corner, over
/// the bottom of `area` (the transcript).
fn draw_suggestions(frame: &mut Frame, area: Rect, commands: &[&Command], selected: usize) {
    let usage = |command: &Command| {
        let gap = if command.args.is_empty() { "" } else { " " };
        format!("/{}{gap}{}", command.name, command.args)
    };
    let usage_width = commands
        .iter()
        .map(|command| usage(command).chars().count())
        .max()
        .unwrap_or(0);
    let rows: Vec<Line> = commands
        .iter()
        .map(|command| {
            Line::from(vec![
                Span::raw(format!(" {:<usage_width$}  ", usage(command))),
                Span::styled(format!("{} ", command.about), Style::new().dim()),
            ])
        })
        .collect();
    let content_width = rows
        .iter()
        .map(Line::width)
        .chain([SUGGESTION_HINT.chars().count()])
        .max()
        .unwrap_or(0);
    let width = u16::try_from(content_width + 2)
        .unwrap_or(u16::MAX)
        .min(area.width);
    let height = u16::try_from(rows.len().min(SUGGESTION_ROWS) + 2)
        .unwrap_or(u16::MAX)
        .min(area.height);
    let popup = Rect {
        x: area.x,
        y: area.bottom() - height,
        width,
        height,
    };
    let block = rounded()
        .border_style(Style::new().cyan())
        .title_bottom(SUGGESTION_HINT.dim());
    let list = List::new(rows.into_iter().map(ListItem::new)).highlight_style(HIGHLIGHT);
    let mut state = ListState::default().with_selected(Some(selected));
    frame.render_widget(Clear, popup);
    frame.render_stateful_widget(list.block(block), popup, &mut state);
}

/// Where a model runs, for the model list: `local`, `Anthropic`, or the
/// server on the `/connect` machine that lists it (`10.0.0.5:8001`).
fn where_label(app: &App, model: &ModelInfo) -> String {
    match model.provider {
        Provider::LmStudio => "local".to_owned(),
        Provider::Anthropic => "Anthropic".to_owned(),
        Provider::Remote => app
            .server_of(&model.id)
            .unwrap_or_else(|| "remote".to_owned()),
    }
}

/// What serves a model, for the model list: `LM Studio`, `Ollama`, `vLLM`,
/// or `API` for Anthropic's.
fn via_label(app: &App, model: &ModelInfo) -> String {
    match model.provider {
        Provider::LmStudio => "LM Studio".to_owned(),
        Provider::Anthropic => "API".to_owned(),
        Provider::Remote => {
            let kind = app.server_kind(&model.id);
            let kind = kind.unwrap_or_else(|| "-".to_owned());
            if app.chat_only(&model.id) {
                format!("{kind} · no tools")
            } else {
                kind
            }
        }
    }
}

/// The model list popup: a dim header row, then one row per model with its
/// state, where it runs and what serves it (`places`, one pair per model);
/// the selected row reversed. The state is `in use` (cyan) for the model
/// turns go to (`in_use`), else `loaded` (green) for one in its server's
/// memory, else blank.
fn draw_picker(
    frame: &mut Frame,
    area: Rect,
    models: &[ModelInfo],
    selected: usize,
    places: &[(String, String)],
    in_use: Option<&str>,
) {
    const HEADER: [&str; 6] = ["model", "quant", "context", "state", "where", "via"];
    let widest = |cells: &mut dyn Iterator<Item = usize>, header: &str| {
        cells.chain([header.len()]).max().unwrap_or(0)
    };
    let longest_id = widest(&mut models.iter().map(|m| m.id.chars().count()), HEADER[0]);
    let quant_width = widest(
        &mut models
            .iter()
            .filter_map(|m| m.quantization.as_deref())
            .map(|q| q.chars().count()),
        HEADER[1],
    );
    let where_width = widest(
        &mut places.iter().map(|(p, _)| p.chars().count()),
        HEADER[4],
    );
    let via_width = widest(
        &mut places.iter().map(|(_, v)| v.chars().count()),
        HEADER[5],
    );

    // On a narrow screen a long id is cut with `…` first, down to
    // `ID_FLOOR`; then the least telling columns go (quant, via, where).
    const ID_FLOOR: usize = 24;
    let room = usize::from(area.width).saturating_sub(2);
    let needed = |id: usize, quant: bool, via: bool, place: bool| {
        let optional = |shown: bool, width: usize| if shown { width + 2 } else { 0 };
        1 + id
            + optional(quant, quant_width)
            + 2 + 7 // context
            + 2 + 6 // state
            + optional(place, where_width)
            + optional(via, via_width)
            + 1
    };
    let layouts = [
        (true, true, true),
        (false, true, true),
        (false, false, true),
        (false, false, false),
    ];
    let (show_quant, show_via, show_where) = layouts
        .into_iter()
        .find(|&(quant, via, place)| needed(longest_id.min(ID_FLOOR), quant, via, place) <= room)
        .unwrap_or((false, false, false));
    let spare = room.saturating_sub(needed(0, show_quant, show_via, show_where));
    let id_width = longest_id.min(spare.max(HEADER[0].len()));
    let fitted = |id: &str| -> String {
        if id.chars().count() <= id_width {
            id.to_owned()
        } else {
            let kept: String = id.chars().take(id_width.saturating_sub(1)).collect();
            format!("{kept}…")
        }
    };
    // Everything before the state column, which gets its own color.
    let before = |id: &str, quant: &str, context: &str| {
        let id = fitted(id);
        let quant = if show_quant {
            format!("  {quant:<quant_width$}")
        } else {
            String::new()
        };
        format!(" {id:<id_width$}{quant}  {context:>7}  ")
    };
    // Everything after it.
    let after = |place: &str, via: &str| {
        let mut text = String::new();
        if show_where {
            text.push_str(&format!("  {place:<where_width$}"));
        }
        if show_via {
            text.push_str(&format!("  {via:<via_width$}"));
        }
        text.push(' ');
        text
    };

    let header = Line::styled(
        format!(
            "{}{:<6}{}",
            before(HEADER[0], HEADER[1], HEADER[2]),
            HEADER[3],
            after(HEADER[4], HEADER[5])
        ),
        Style::new().dim(),
    );
    let rows: Vec<Line> = models
        .iter()
        .zip(places)
        .map(|(m, (place, via))| {
            let quant = m.quantization.as_deref().unwrap_or("-");
            let context = m.context_length().map_or("-".to_owned(), context_label);
            let state = if in_use == Some(m.id.as_str()) {
                Span::styled("in use", Style::new().cyan().bold())
            } else if m.state == ModelState::Loaded {
                Span::styled("loaded", Style::new().green())
            } else {
                Span::raw("      ")
            };
            Line::from(vec![
                Span::raw(before(&m.id, quant, &context)),
                state,
                Span::raw(after(place, via)),
            ])
        })
        .collect();

    let content_width = rows
        .iter()
        .map(Line::width)
        .chain([header.width(), PICKER_HINT.chars().count()])
        .max()
        .unwrap_or(0);
    let popup = centered(area, content_width + 2, rows.len() + 3);

    let block = rounded()
        .title(" pick a model ")
        .title_bottom(PICKER_HINT.dim());
    let inner = block.inner(popup);
    let [header_row, list_area] =
        Layout::vertical([Constraint::Length(1), Constraint::Fill(1)]).areas(inner);
    let list = List::new(rows.into_iter().map(ListItem::new)).highlight_style(HIGHLIGHT);
    let mut state = ListState::default().with_selected(Some(selected));
    frame.render_widget(Clear, popup);
    frame.render_widget(block, popup);
    frame.render_widget(header, header_row);
    frame.render_stateful_widget(list, list_area, &mut state);
}

/// The `/sessions` popup: one row per saved session, newest first, as
/// `<title>  <how long ago>  <n> messages` in aligned columns (the last two
/// dim), the selected row reversed. `now` is the time ages are measured from.
fn draw_sessions(
    frame: &mut Frame,
    area: Rect,
    entries: &[SessionSummary],
    selected: usize,
    now: u64,
) {
    let titles: Vec<&str> = entries
        .iter()
        .map(|e| {
            if e.title.is_empty() {
                "(untitled)"
            } else {
                e.title.as_str()
            }
        })
        .collect();
    let ages: Vec<String> = entries
        .iter()
        .map(|e| relative_time(e.updated, now))
        .collect();
    let title_width = titles.iter().map(|t| t.chars().count()).max().unwrap_or(0);
    let age_width = ages.iter().map(String::len).max().unwrap_or(0);
    let rows: Vec<Line> = entries
        .iter()
        .zip(titles.iter().zip(&ages))
        .map(|(entry, (title, age))| {
            let count = match entry.messages {
                1 => "1 message".to_owned(),
                n => format!("{n} messages"),
            };
            Line::from(vec![
                Span::raw(format!(" {title:<title_width$}  ")),
                Span::styled(format!("{age:>age_width$}  {count} "), Style::new().dim()),
            ])
        })
        .collect();

    let content_width = rows
        .iter()
        .map(Line::width)
        .chain([PICKER_HINT.chars().count()])
        .max()
        .unwrap_or(0);
    let popup = centered(area, content_width + 2, rows.len() + 2);
    let block = rounded()
        .title(" resume a session ")
        .title_bottom(PICKER_HINT.dim());
    let list = List::new(rows.into_iter().map(ListItem::new)).highlight_style(HIGHLIGHT);
    let mut state = ListState::default().with_selected(Some(selected));
    frame.render_widget(Clear, popup);
    frame.render_stateful_widget(list.block(block), popup, &mut state);
}

/// The `/login` popup: one row per provider, the selected row reversed.
fn draw_login_providers(frame: &mut Frame, area: Rect, selected: usize) {
    let rows: Vec<Line> = LOGIN_PROVIDERS
        .iter()
        .map(|provider| Line::raw(format!(" {provider} ")))
        .collect();
    let content_width = rows
        .iter()
        .map(Line::width)
        .chain([PICKER_HINT.chars().count()])
        .max()
        .unwrap_or(0);
    let popup = centered(area, content_width + 2, rows.len() + 2);
    let block = rounded().title(" sign in ").title_bottom(PICKER_HINT.dim());
    let list = List::new(rows.into_iter().map(ListItem::new)).highlight_style(HIGHLIGHT);
    let mut state = ListState::default().with_selected(Some(selected));
    frame.render_widget(Clear, popup);
    frame.render_stateful_widget(list.block(block), popup, &mut state);
}

/// The `Load <id>? (y/n)` popup.
fn draw_confirm(frame: &mut Frame, area: Rect, model: &ModelInfo) {
    let text = format!("Load {}? (y/n)", model.id);
    let popup = centered(area, text.chars().count() + 4, 3);
    frame.render_widget(Clear, popup);
    frame.render_widget(Paragraph::new(text).centered().block(rounded()), popup);
}

/// The `allow <tool>?` prompt, drawn where the input box goes, in a yellow
/// box because the turn is waiting on the user: one row per
/// [`PermissionOption`] (worded for the call's `scope`), `❯` and the
/// highlight on the `selected` one, the others dim, and the keys in the
/// bottom border. The change itself is not repeated: the transcript shows it
/// under the call's tool line.
fn draw_permission_prompt(frame: &mut Frame, area: Rect, name: &str, scope: &str, selected: usize) {
    // Borders, padding and the `❯ ` marker take six columns; a long scope
    // (a whole command) is cut rather than run under the border.
    let room = usize::from(area.width).saturating_sub(6);
    let lines: Vec<Line> = PermissionOption::ALL
        .iter()
        .enumerate()
        .map(|(i, option)| {
            let mut label = option.label(scope);
            if label.chars().count() > room {
                label = label.chars().take(room.saturating_sub(1)).collect();
                label.push('…');
            }
            if i == selected {
                Line::styled(format!("❯ {label}"), HIGHLIGHT.bold())
            } else {
                Line::styled(format!("  {label}"), Style::new().dim())
            }
        })
        .collect();
    let block = rounded()
        .border_style(Style::new().yellow())
        .title(Span::styled(
            format!(" allow {name}? "),
            Style::new().yellow().bold(),
        ))
        .title_bottom(PERMISSION_HINT.dim())
        .padding(Padding::horizontal(1));
    frame.render_widget(Paragraph::new(lines).block(block), area);
}

/// A context length in thousands, e.g. 262144 -> `262k`.
fn context_label(tokens: u64) -> String {
    format!("{}k", tokens / 1000)
}

/// A `width` x `height` rect centered in `area`, shrunk to fit.
fn centered(area: Rect, width: usize, height: usize) -> Rect {
    let width = u16::try_from(width).unwrap_or(u16::MAX).min(area.width);
    let height = u16::try_from(height).unwrap_or(u16::MAX).min(area.height);
    Rect {
        x: area.x + (area.width - width) / 2,
        y: area.y + (area.height - height) / 2,
        width,
        height,
    }
}
