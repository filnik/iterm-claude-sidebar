# iterm-claude-sidebar

An iTerm2 Toolbelt panel that lists the Claude Code sessions running in the front iTerm2 window, with their
subagents, Codex runs, git branch, pull request, listening ports and notifications.

<!-- TODO: add a screenshot of the panel, light and dark, at docs/img/panel.png -->

The panel is a small Python script: it runs inside iTerm2's Python runtime, serves a page on `127.0.0.1`, and
iTerm2 shows that page in the Toolbelt. It refreshes every 2 seconds. Status: maintained, one maintainer.

## What it shows

One card per Claude Code session whose terminal is a tab of the front window, newest first:

- **Status dot**: pulsing while Claude works, a ring when idle, red when the session waits for you.
- **Title**: the iTerm2 session name when it says more than the profile or folder, then the first prompt.
- **Details**: folder, model, the tool Claude is running right now (or "thinking"), time since the last activity.
- **Branch and pull request**: the checked-out branch (or the remote branch on a detached HEAD), and its pull
  request number and state from `gh`.
- **Ports**: TCP ports that processes started by the session listen on, such as dev servers.
- **Workers**: running subagents and `codex exec` runs started by the session, each with its current step; red
  after 5 minutes without activity.
- **💬 Notifications** written by your own hooks, see [Notifications](#notifications).
- **Stage**: an optional label from a board tool, see [Board](#board).

Click a card to bring its tab to the front.

## Requirements

- macOS with [iTerm2](https://iterm2.com) and its Python API turned on: **Settings > General > Magic > Enable
  Python API**.
- iTerm2's Python runtime 3.11 or later (**Scripts > Manage > Install Python Runtime**). It includes the `iterm2`
  module; the panel needs nothing else outside the standard library.
- A Claude Code version with the `claude agents --json` command, which the panel uses to list sessions.
- Optional: [GitHub CLI](https://cli.github.com) `gh`, logged in, for pull requests; the Codex CLI, for Codex runs.

## Install

```sh
git clone https://github.com/filnik/iterm-claude-sidebar.git ~/iterm-claude-sidebar
mkdir -p "$HOME/Library/Application Support/iTerm2/Scripts/AutoLaunch"
ln -s ~/iterm-claude-sidebar/claude_panel.py "$HOME/Library/Application Support/iTerm2/Scripts/AutoLaunch/claude_panel.py"
```

Any folder works for the clone: the launcher follows the symlink and loads the panel from there. Then start it
once from **Scripts > AutoLaunch > claude_panel.py** (iTerm2 starts it by itself from the next launch), open
**View > Show Toolbelt** and tick **Claude** in **View > Toolbelt**.

Edits to `claude_sidebar.py` and to the config file apply on the next refresh. A new `port` or a change to
`serve()` or `main()` needs a restart of the script: **Scripts > Manage > Console**, select `claude_panel.py`,
**Restart**.

## Configuration

The panel reads `~/.config/claude-sidebar/config.toml`, or the file named by the `CLAUDE_SIDEBAR_CONFIG`
environment variable. The file and each key are optional. [`config.example.toml`](config.example.toml) lists every
key with comments; copy it to start.

| Key | Default | Meaning |
|---|---|---|
| `language` | `"en"` | Panel language: `en`, `it`, `fr` or `de`; anything else falls back to `en` |
| `port` | `47321` | Port of the local web server, on `127.0.0.1` only |
| `claude` | searched | Path of `claude`; searched on `PATH`, then in `~/.local/bin`, `/opt/homebrew/bin`, `/usr/local/bin` |
| `gh` | searched | Path of `gh`, searched the same way; without it the panel shows no pull requests |
| `alerts_dir` | `~/.cache/claude-sidebar/alerts` | Where hooks write [notifications](#notifications) |
| `statusline_dir` | `~/.cache/claude-sidebar/statusline` | Where a status-line script writes [session repositories](#repository-of-a-session) |
| `[[accounts]]` | one account in `~/.claude` | One table per Claude Code account: `label` and `config_dir` (its `CLAUDE_CONFIG_DIR`) |
| `[board]` | off | Optional [board](#board): `url` or `process` and `path`, `checkout_root`, `stages` |

Two accounts, for example a personal and a work one:

```toml
[[accounts]]
label = "personal"
config_dir = "~/.claude"

[[accounts]]
label = "work"
config_dir = "~/.claude-work"
```

If the file cannot be parsed, the panel shows the error instead of the sessions.

## Integrations

The panel reads three optional sources that other tools write. Each one is a plain file or a JSON endpoint, so
any hook or script can feed it.

### Notifications

A hook appends one JSON object per line to `<alerts_dir>/<iTerm2 session id>.jsonl`:

```json
{"at": 1767225600, "text": "Waiting for your answer"}
```

- `at`: Unix time in seconds; `text`: the message.
- The iTerm2 session id is the part of `$ITERM_SESSION_ID` after the colon.
- A notification shows as 💬 on the session's card until you type a prompt or a `!` command in that session, or
  while you are looking at that tab. When none is left, the panel deletes the file. **Mark read** hides them in the
  panel only.

For example, from a Claude Code `Notification` hook:

```sh
dir=~/.cache/claude-sidebar/alerts && mkdir -p "$dir"
python3 -c 'import json, sys, time; print(json.dumps({"at": time.time(), "text": sys.argv[1]}))' \
  "Waiting for your answer" >> "$dir/${ITERM_SESSION_ID#*:}.jsonl"
```

### Repository of a session

Sessions often start in a parent folder and work in a repository below it. To show that repository's folder,
branch and pull request, a status-line script writes its absolute path to `<statusline_dir>/repo-<Claude session
id>`, a text file with one line. Claude Code passes the session id to the status-line command as `session_id` in
its JSON input. Without the file the panel uses the folder the session started in.

### Board

A board is any tool that tracks sessions through stages, such as a local dashboard. When `[board]` is set, the
panel reads its JSON every 4 seconds, from `url`, or from `http://127.0.0.1:<port><path>` where `<port>` is the
lowest TCP port that the process matching the `process` regular expression listens on, then the next one each time
the answer is not the board's JSON. The JSON:

```json
{"agents": [{"sid": "<Claude session id>", "stage": 1, "where": "repo-1"}]}
```

- `stage`: index into `stages`; a number outside the list, such as `-1`, shows no label.
- `where`: a folder relative to `checkout_root`. When it holds a `.git` folder, the panel uses it as the session's
  repository, ahead of the status-line file.
- Entries without `sid` are ignored.

## Security and privacy

- The server listens on `127.0.0.1` only. Its `/api` returns the prompts, current commands and folders of your
  sessions.
- Every request must start with a secret token, a new one each time the script starts, which only iTerm2 gets, in
  the panel's address. Programs that can only connect to local ports, such as other users' programs or sandboxed
  apps, cannot read `/api` or switch tabs. Programs running as your user can still read the token from iTerm2's
  preferences, just as they can read the transcripts in `~/.claude`.
- Requests whose `Host` header is not `127.0.0.1:<port>` or `localhost:<port>` are refused, which blocks DNS
  rebinding: a web page cannot read `/api` through a domain that resolves to your machine.
- Switching tabs (`/activate`) only accepts a `POST` from the panel's own page: other origins and requests
  without the panel's custom header are refused, so other web pages cannot switch your tabs.
- No telemetry. The only network traffic is `gh pr view` to GitHub, and the board URL if you set one. Locally the
  panel runs `claude agents --json`, `ps`, `lsof`, `git`, `gh` and `curl`, and reads Claude Code and Codex
  transcripts.

To report a vulnerability, see [SECURITY.md](SECURITY.md).

## Troubleshooting

- **No Claude sessions in this window**: the panel matches sessions to the front window's tabs by terminal; check
  that `claude agents --json` lists them, and set `claude` in the config if iTerm2 cannot find it.
- **No pull requests**: `gh` was not found or is not logged in; set `gh` in the config.
- **Panel not reachable**: the script is not running or the port is taken; check **Scripts > Manage > Console**.
- **Panel shows `not found`**: it still has the address of an earlier start; untick and tick **Claude** in
  **View > Toolbelt**.

## Development

```sh
python3 -m unittest test_claude_sidebar
```

The tests need Python 3.11 or later and no iTerm2. Issues and small pull requests with a test are welcome; this
is a one-maintainer project, so answers can take a while.

## License

[MIT](LICENSE)
