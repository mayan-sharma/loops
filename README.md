# loops

A coding agent for your terminal that runs on the models you choose: ones on
your own machine, ones served on another box on your network, or Claude.

loops reads, edits and runs code in the directory you start it in, asks before
it changes anything, and keeps every conversation so you can pick it up later.
It is written in Rust and ships as a single binary.

## Features

- **Any model, one list.** Local models through LM Studio, models on another
  machine through vLLM, Ollama or LM Studio, and Claude through the Anthropic
  API all appear together in `/model`.
- **Find servers by address.** `/connect 10.0.0.5` looks over the machine,
  works out what is running on which port, and lists every model it finds.
- **Tools with a permission prompt.** The model can read and list files freely;
  editing, writing and running commands ask first, with a preview of the change.
- **A browser of its own.** With `/browser on` the model can open pages in a
  Chrome window, see them as screenshots, and click, type and scroll.
- **Your screen.** With `/computer on` the model sees your main screen and
  uses your mouse and keyboard, in any program, while a glow round the
  screen shows that it does. Windows only so far.
- **Readable output.** Replies render as Markdown (headings, lists, tables,
  code blocks), wrapped to the terminal with their indentation kept; tool calls
  are one line each unless they have output worth showing.
- **Sessions.** Every conversation is saved per directory and can be resumed.
- **Context control.** See how full the model's window is, compact the
  conversation, cap reply length and set how much the model thinks.
- **Project instructions.** An `AGENTS.md` in the working directory is sent to
  the model at the start of a session.
- **Headless mode.** `loops --print` runs one turn and exits, for scripts and
  benchmarks.

## Install

loops needs a recent Rust toolchain (edition 2024) and runs on macOS and Linux.

```
git clone https://github.com/mayan-sharma/loops
cd loops
cargo install --path crates/loops-tui   # installs the `loops` binary
```

You also need at least one source of models:

- [LM Studio](https://lmstudio.ai) on this machine, with its `lms` CLI on PATH, or
- a machine on your network running vLLM, Ollama or LM Studio, or
- an Anthropic API key.

## Quick start

```
cd your-project
loops
```

Then pick a model with `/model` and type what you want done. `/help` lists
every command.

## Models

### On this machine

loops talks to LM Studio's local server, starting it if needed. `/model` lists
the installed models; picking one that is not in memory asks before loading it,
and `/unload` frees it again.

### On another machine

```
/connect 10.0.0.5        # look over the machine for model servers
/connect 10.0.0.5 spark  # the same, and call it `spark` in the model list
/connect 10.0.0.5:9000   # only the server on that port
```

Given just a host, loops asks ports 1234, 8000-8010, 8080 and 11434 for their
models and recognises vLLM, Ollama and LM Studio. The model list then shows,
for each model, where it runs (`spark:8001`) and what serves it:

```
 model          context  state   where        via
 qwen3.8-27b       131k  loaded  spark:8000   vLLM
 gemma4:e4b        131k  in use  spark:11434  Ollama
 gemma:7b            8k          spark:11434  Ollama · no tools
```

- `in use` marks the model your messages go to; `loaded` means it is in that
  server's memory.
- Requests go straight to the server that lists the model. Only inference
  happens there: files are read and commands run on your machine.
- The machine is looked over once, on `/connect`. Run `/connect` again to pick
  up a server started since. `/disconnect` forgets the machine.
- The connection and the model you used last are remembered across restarts.

What a server needs for loops to use it:

- It must listen on the network, not only on `127.0.0.1`.
- For tool calls, vLLM must be started with `--enable-auto-tool-choice
  --tool-call-parser <parser>`. A model that cannot call tools still works for
  chat; loops says so when you pick it.
- Servers that require an API key are not supported yet and are skipped.

### Claude

`/login` takes an Anthropic API key, checks it and saves it; `/logout` removes
it. A key in `ANTHROPIC_API_KEY` takes precedence over the saved one.

## Commands

| Command | What it does |
|---|---|
| `/model` | pick a model |
| `/unload` | unload the current local model |
| `/connect [address] [name]` | use the models served on another machine |
| `/disconnect` | forget that machine |
| `/login`, `/logout` | add or remove an Anthropic API key |
| `/clear`, `/new` | start a new session; the old one stays saved |
| `/sessions` | list this directory's sessions and resume one |
| `/context` | tokens used and left in the model's window |
| `/compact` | summarise the conversation to free the window |
| `/think [level]` | how much the model thinks: `off`, `low`, `medium`, `high`, `default` |
| `/max-tokens [n]` | cap each reply at `n` tokens (`off` for no cap) |
| `/browser [on\|off]` | let the model use a Chrome window of its own |
| `/computer [on\|off]` | let the model use your screen, mouse and keyboard |
| `/help` | list commands and keys |
| `/quit`, `/exit` | exit (also Ctrl+C or Ctrl+D) |

Writing a message: Enter sends it and Shift+Enter starts a new line; the box
grows as you type and pasted text keeps its line breaks. In a terminal that
cannot tell Shift+Enter from Enter, use Alt+Enter, Ctrl+J, or end the line
with `\` and press Enter.

Typing `/` opens the list of commands and narrows it as you type: ↑/↓ move,
Tab completes the highlighted one, Enter runs it, Esc closes the list.

Keys: Esc cancels the running turn and Ctrl+O toggles full command output. The
mouse wheel and the ↑/↓ keys scroll the transcript, PageUp and PageDown scroll
further, and End returns to the bottom. Text selection with the mouse works as
usual, since loops does not capture it.

## Tools and permissions

The model works inside the directory loops was started in.

| Tool | Asks first |
|---|---|
| `read_file`, `list_files`, `grep` | no |
| `edit_file`, `write_file`, `bash` | yes |

A permission prompt shows what the call would do and offers yes, yes and don't
ask again, or no. "Don't ask again" lasts for the run; for `bash` it covers
only that exact command.

### Browser

`/browser on` adds seven tools, for the rest of the run or until `/browser off`:

| Tool | Asks first |
|---|---|
| `screenshot`, `scroll`, `wait` | no |
| `navigate`, `click`, `type`, `key` | yes |

- The model sees the page as a 1280x800 screenshot and clicks by pixel
  position, so it needs a model that takes images. Each action returns a new
  screenshot with the page's address, title and scroll position; only the
  newest three screenshots are kept in the conversation.
- Chrome (or Edge or Chromium) starts when the model first uses a tool, with
  its own profile in `~/.loops/browser`: your own tabs and logins are out of
  its reach, and what the model signs in to there stays for the next run.
  `/browser off` or quitting closes it.
- "Don't ask again" for `navigate` covers one site. `navigate` opens `http`
  and `https` addresses only.
- `type` types into the field that was clicked; a line break in the text
  presses Enter. `key` presses a key or several together (`enter`, `ctrl+a`);
  `alt+left`, `alt+right` and `f5` go back, forward and reload.
- A page's `alert` or `confirm` dialog is accepted and reported to the model.
  A link that opens a new tab is followed.
- A turn may take 50 rounds instead of 20 while the tools are on, since every
  click is a round.

### Computer use

`/computer on` lets the model use the computer you are sitting at: it sees
your main screen and moves your mouse and types on your keyboard, in whatever
programs are open. It adds `screenshot`, `zoom`, `click`, `drag`, `type`,
`key`, `scroll` and `wait`, the same names and results as the browser tools,
so the two cannot be on together: turning one on turns the other off.

- **Nothing here asks first.** Turning it on is the one time you are asked;
  after that the model clicks and types without a prompt. There is no sandbox:
  it acts in your own session, with your windows and your logins.
- **You can see it.** While a turn uses the screen its edges glow, in
  colours that flow round it. The pointer glides to where it clicks, with a
  light under it, a tail behind it and a ripple from each click. All of it
  fades when the turn ends.
- **You can stop it.** Press Esc, click, turn the wheel, or move the mouse
  more than a nudge: the colour drains from the glow, the pointer's light
  goes, and every further action of the turn is refused. Esc still reaches
  the program in front.
- **Recording it.** Windows keeps that light out of screenshots and screen
  recordings, the model's included. To film loops at work, start it with
  `LOOPS_RECORDABLE=1`: recorders then see the light, and it goes dark for
  an instant at each of the model's screenshots.
- The model gets the main monitor as a picture at most 1280 pixels wide and
  clicks by position, so it needs a model that takes images. `zoom` shows it
  a part of the screen at full size, for small text.
- Keep loops itself on a second monitor if you have one: the model sees and
  uses only the main one, and a click on loops's own window would type into it.
- Windows only so far. Programs running as administrator cannot be driven:
  Windows drops the input.

## Sessions

Conversations are saved under `~/.loops/sessions`, grouped by working
directory. `/sessions` lists them, and `loops --resume [id]` opens the latest
one, or the one named, at start.

## Headless mode

```
loops --print "fix the failing test in parser.py" --model <id>
```

runs one agent turn in the current directory and exits. The final answer goes
to stdout and a log of the turn to stderr. Every tool call is allowed without
asking, so use it where that is acceptable. `loops --help` lists the options,
among them `--max-rounds`, `--timeout`, `--think`, `--max-tokens` and
`--stats <path>` for a JSON summary. `--browser` adds the browser tools, and
`--headless` runs that Chrome without a window; `--computer` adds the
computer-use tools instead. Exit codes: 0 done, 1 the turn
failed or timed out, 2 setup error.

## Configuration

- `~/.loops/auth.json` holds the Anthropic key, the connected machine and the
  model last in use. It is created readable by its owner only.
- `ANTHROPIC_API_KEY` overrides the saved key.
- `LOOPS_BASE_URL` points loops at a different address for the local LM Studio
  server, for one run (from inside a container, for example).
- `LOOPS_CHROME` names the browser program to run for `/browser`, when Chrome
  is not installed in the usual place.
- `LOOPS_RECORDABLE`, set to anything, lets screen recorders see the light
  `/computer` draws on the screen.

## Benchmark

`bench/` holds 50 coding tasks in the [Harbor](https://harborframework.com)
format, each run in its own Docker container with hidden tests, and a runner
that scores loops against other agents on the same model. See
[bench/README.md](bench/README.md).

## Layout

- `crates/loops-core`: model providers, the agent loop, tools (files, shell,
  browser, screen) and sessions. No UI.
- `crates/loops-tui`: the terminal interface and the `loops` binary.
- `bench/`: the benchmark tasks, agent adapters and runner.

## License

[MIT](LICENSE)
