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
`--stats <path>` for a JSON summary. Exit codes: 0 done, 1 the turn failed or
timed out, 2 setup error.

## Configuration

- `~/.loops/auth.json` holds the Anthropic key, the connected machine and the
  model last in use. It is created readable by its owner only.
- `ANTHROPIC_API_KEY` overrides the saved key.
- `LOOPS_BASE_URL` points loops at a different address for the local LM Studio
  server, for one run (from inside a container, for example).

## Benchmark

`bench/` holds 50 coding tasks in the [Harbor](https://harborframework.com)
format, each run in its own Docker container with hidden tests, and a runner
that scores loops against other agents on the same model. See
[bench/README.md](bench/README.md).

## Layout

- `crates/loops-core`: model providers, the agent loop, tools and sessions. No UI.
- `crates/loops-tui`: the terminal interface and the `loops` binary.
- `bench/`: the benchmark tasks, agent adapters and runner.

## License

[MIT](LICENSE)
