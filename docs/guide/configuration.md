# Configuration

The panel reads `~/.config/claude-sidebar/config.toml`, or the file named by the `CLAUDE_SIDEBAR_CONFIG`
environment variable. The file and each key are optional: a missing key keeps its default. Copy
[`config.example.toml`](../../config.example.toml), which lists every key with comments.

Changes apply on the next refresh, except `port`, which needs a restart of the script
([how](setup.md#update)). The file lives outside the clone, so `git pull` leaves it alone. If it cannot be read,
the panel shows `Panel error:` with the file and the problem instead of the sessions.

## Keys

| Key | Default | Meaning |
|---|---|---|
| `language` | `"en"` | Panel language, see [Languages](#languages) |
| `port` | `47321` | Port of the local web server, on `127.0.0.1` only |
| `claude` | searched | Path of `claude`; searched on `PATH`, then in `~/.local/bin`, `/opt/homebrew/bin`, `/usr/local/bin` |
| `gh` | searched | Path of `gh`, searched the same way; without it the panel shows no pull requests |
| `alerts_dir` | `~/.cache/claude-sidebar/alerts` | Where hooks write [notifications](integrations.md#notifications) |
| `statusline_dir` | `~/.cache/claude-sidebar/statusline` | Where a status-line script writes [session repositories](integrations.md#repository-of-a-session) |
| `[[accounts]]` | one account in `~/.claude` | See [Accounts](#accounts) |
| `[board]` | off | See [Board](integrations.md#board) |

Paths may start with `~`.

## Accounts

One `[[accounts]]` table per Claude Code account, with its config folder (its `CLAUDE_CONFIG_DIR`) and a label.
The panel runs `claude agents --json` once per account and reads that account's transcripts, so sessions of all
accounts appear together. Without a `label`, the folder name is used; without any table, the one account is
`~/.claude`.

```toml
[[accounts]]
label = "personal"
config_dir = "~/.claude"

[[accounts]]
label = "work"
config_dir = "~/.claude-work"
```

## Languages

`language` sets the panel's words and time units: `en` (English), `it` (Italian), `fr` (French) or `de`
(German). Any other value falls back to `en`.
