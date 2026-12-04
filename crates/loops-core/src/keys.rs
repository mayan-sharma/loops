//! The keys the `key` tool can press, by the names a model writes for them.
//!
//! One table serves both places a key can go: a browser tab
//! ([`crate::browser`]), which wants the web's names for a key, and the real
//! keyboard ([`crate::desktop`]), which wants Windows's number for it. The
//! number is the same in both: the DevTools protocol took it from Windows.
//!
//! Keys pressed together are written with `+` between them, the held ones
//! first: `ctrl+shift+t`. Names are matched without regard to case, spaces or
//! underscores, so `Page_Down`, `PageDown` and `pagedown` are one key.

use anyhow::{Result, bail};

/// One key of the keyboard.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Key {
    /// The name it is shown by: `enter`, `a`, `f5`.
    pub name: String,
    /// Windows's virtual-key code.
    pub vk: u16,
    /// The web's name for where the key is on the keyboard: `Enter`, `KeyA`.
    pub code: String,
    /// The web's name for what the key means: `Enter`, `a`, `ArrowUp`.
    pub key: String,
    /// What pressing it alone types, if anything.
    pub text: Option<String>,
    /// Whether Windows counts it among the extended keys (the arrows, Home,
    /// Delete and their neighbours), which must be sent marked as such or
    /// they are taken for the number pad's.
    pub extended: bool,
}

/// A key pressed while others are held: `ctrl+shift+t`. Alone, just the key.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Chord {
    /// Whether Ctrl is held.
    pub ctrl: bool,
    /// Whether Alt is held.
    pub alt: bool,
    /// Whether Shift is held.
    pub shift: bool,
    /// Whether the Windows key (Command on a Mac) is held.
    pub meta: bool,
    /// The key pressed.
    pub key: Key,
}

/// Windows's code for Ctrl.
pub const VK_CONTROL: u16 = 0x11;
/// Windows's code for Alt.
pub const VK_ALT: u16 = 0x12;
/// Windows's code for Shift.
pub const VK_SHIFT: u16 = 0x10;
/// Windows's code for the left Windows key.
pub const VK_META: u16 = 0x5B;
/// Windows's code for Enter.
pub const VK_ENTER: u16 = 0x0D;
/// Windows's code for Tab.
pub const VK_TAB: u16 = 0x09;

/// A row of [`NAMED`]: the names a model may write for a key (the first is
/// the one shown), its Windows code, the web's `code` and `key` for it, what
/// it types, and whether it is an extended key.
type Named = (
    &'static [&'static str],
    u16,
    &'static str,
    &'static str,
    Option<&'static str>,
    bool,
);

/// The keys with names.
#[rustfmt::skip]
const NAMED: &[Named] = &[
    (&["enter", "return"],            VK_ENTER, "Enter",      "Enter",      Some("\r"), false),
    (&["tab"],                        VK_TAB,   "Tab",        "Tab",        None,       false),
    (&["escape", "esc"],              0x1B,     "Escape",     "Escape",     None,       false),
    (&["backspace"],                  0x08,     "Backspace",  "Backspace",  None,       false),
    (&["delete", "del"],              0x2E,     "Delete",     "Delete",     None,       true),
    (&["insert", "ins"],              0x2D,     "Insert",     "Insert",     None,       true),
    (&["space", "spacebar"],          0x20,     "Space",      " ",          Some(" "),  false),
    (&["up", "arrowup"],              0x26,     "ArrowUp",    "ArrowUp",    None,       true),
    (&["down", "arrowdown"],          0x28,     "ArrowDown",  "ArrowDown",  None,       true),
    (&["left", "arrowleft"],          0x25,     "ArrowLeft",  "ArrowLeft",  None,       true),
    (&["right", "arrowright"],        0x27,     "ArrowRight", "ArrowRight", None,       true),
    (&["home"],                       0x24,     "Home",       "Home",       None,       true),
    (&["end"],                        0x23,     "End",        "End",        None,       true),
    (&["pageup", "pgup", "prior"],    0x21,     "PageUp",     "PageUp",     None,       true),
    (&["pagedown", "pgdn", "next"],   0x22,     "PageDown",   "PageDown",   None,       true),
    (&["ctrl", "control"],            VK_CONTROL, "ControlLeft", "Control", None,       false),
    (&["alt", "option"],              VK_ALT,   "AltLeft",    "Alt",        None,       false),
    (&["shift"],                      VK_SHIFT, "ShiftLeft",  "Shift",      None,       false),
    (&["win", "windows", "meta", "super", "cmd", "command"],
                                      VK_META,  "MetaLeft",   "Meta",       None,       true),
    (&["-", "minus"],                 0xBD,     "Minus",      "-",          Some("-"),  false),
    (&["=", "equal", "equals"],       0xBB,     "Equal",      "=",          Some("="),  false),
    (&[",", "comma"],                 0xBC,     "Comma",      ",",          Some(","),  false),
    (&[".", "period"],                0xBE,     "Period",     ".",          Some("."),  false),
    (&["/", "slash"],                 0xBF,     "Slash",      "/",          Some("/"),  false),
    (&[";", "semicolon"],             0xBA,     "Semicolon",  ";",          Some(";"),  false),
    (&["'", "quote"],                 0xDE,     "Quote",      "'",          Some("'"),  false),
    (&["[", "bracketleft"],           0xDB,     "BracketLeft", "[",         Some("["),  false),
    (&["]", "bracketright"],          0xDD,     "BracketRight", "]",        Some("]"),  false),
    (&["\\", "backslash"],            0xDC,     "Backslash",  "\\",         Some("\\"), false),
    (&["`", "backquote", "grave"],    0xC0,     "Backquote",  "`",          Some("`"),  false),
];

impl Key {
    /// The key called `name`, if there is one: a named key, a letter, a
    /// digit, or `f1` to `f24`.
    fn named(name: &str) -> Option<Self> {
        let name: String = name
            .chars()
            .filter(|c| !c.is_whitespace() && *c != '_')
            .flat_map(char::to_lowercase)
            .collect();
        for (names, vk, code, key, text, extended) in NAMED {
            if names.contains(&name.as_str()) {
                return Some(Self {
                    name: names[0].to_owned(),
                    vk: *vk,
                    code: (*code).to_owned(),
                    key: (*key).to_owned(),
                    text: text.map(str::to_owned),
                    extended: *extended,
                });
            }
        }
        let plain = |vk: u16, code: String, text: bool| Self {
            name: name.clone(),
            vk,
            code,
            key: name.clone(),
            text: text.then(|| name.clone()),
            extended: false,
        };
        match name.as_bytes() {
            // A letter's code is its capital's place in ASCII, a digit's its own.
            [letter @ b'a'..=b'z'] => {
                let capital = letter.to_ascii_uppercase();
                Some(plain(
                    u16::from(capital),
                    format!("Key{}", capital as char),
                    true,
                ))
            }
            [digit @ b'0'..=b'9'] => Some(plain(
                u16::from(*digit),
                format!("Digit{}", *digit as char),
                true,
            )),
            [b'f', number @ ..] => {
                let number: u16 = std::str::from_utf8(number).ok()?.parse().ok()?;
                let mut key = (1..=24)
                    .contains(&number)
                    .then(|| plain(0x70 + number - 1, format!("F{number}"), false))?;
                key.key = format!("F{number}");
                Some(key)
            }
            _ => None,
        }
    }
}

impl Chord {
    /// Reads `keys` as the model wrote them: `enter`, `ctrl+a`, `alt+left`,
    /// `ctrl+shift+t`. All but the last must be keys that are held (Ctrl,
    /// Alt, Shift, Windows); the last is any key, one of those included.
    pub fn parse(keys: &str) -> Result<Self> {
        let names: Vec<&str> = keys.split('+').map(str::trim).collect();
        let Some((last, held)) = names.split_last() else {
            bail!("no key given");
        };
        let unknown = |name: &str| {
            anyhow::anyhow!(
                "{name:?} is not a key: use names like enter, tab, escape, backspace, delete, \
                 space, up, down, left, right, home, end, pageup, pagedown, f5, a letter or a \
                 digit, with ctrl, alt, shift or win held, as in ctrl+a"
            )
        };
        let key = Key::named(last).ok_or_else(|| unknown(last))?;
        let mut chord = Self {
            ctrl: false,
            alt: false,
            shift: false,
            meta: false,
            key,
        };
        for name in held {
            match Key::named(name).map(|key| key.vk) {
                Some(VK_CONTROL) => chord.ctrl = true,
                Some(VK_ALT) => chord.alt = true,
                Some(VK_SHIFT) => chord.shift = true,
                Some(VK_META) => chord.meta = true,
                Some(_) => bail!("{name:?} cannot be held: only ctrl, alt, shift and win can"),
                None => return Err(unknown(name)),
            }
        }
        Ok(chord)
    }

    /// The chord as it is shown: `ctrl+shift+t`.
    pub fn name(&self) -> String {
        let held = [
            (self.ctrl, "ctrl+"),
            (self.alt, "alt+"),
            (self.shift, "shift+"),
            (self.meta, "win+"),
        ];
        let mut name: String = held.iter().filter(|(on, _)| *on).map(|(_, n)| *n).collect();
        name.push_str(&self.key.name);
        name
    }

    /// The Windows codes of the keys held, in the order they go down.
    pub fn held(&self) -> Vec<u16> {
        let held = [
            (self.ctrl, VK_CONTROL),
            (self.alt, VK_ALT),
            (self.shift, VK_SHIFT),
            (self.meta, VK_META),
        ];
        held.iter()
            .filter(|(on, _)| *on)
            .map(|(_, vk)| *vk)
            .collect()
    }

    /// What the chord types into a text field: the key's text, a capital
    /// with Shift, and nothing when Ctrl, Alt or the Windows key is held,
    /// since that makes it a command.
    pub fn text(&self) -> Option<String> {
        if self.ctrl || self.alt || self.meta {
            return None;
        }
        let text = self.key.text.as_ref()?;
        Some(if self.shift {
            text.to_uppercase()
        } else {
            text.clone()
        })
    }

    /// Whether this is exactly `held`+`key`, both written as in [`Chord::parse`].
    pub fn is(&self, keys: &str) -> bool {
        Self::parse(keys).is_ok_and(|other| other == *self)
    }
}
