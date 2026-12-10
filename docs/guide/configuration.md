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
| `updates` | asked in the panel | `"auto"`, `"notify"` or `"off"`, see [Updates](#updates) |
| `notifications` | `true` | `false` turns off the [notifications](#notifications) the panel posts |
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

## Notifications

The panel posts a macOS notification, through iTerm2, when a Claude session starts waiting for you and when a hook
writes a new alert ([details](panel.md#notifications)). `notifications = false` turns both off. Any value that is
not `true` or `false` counts as `false`, and the panel says so until you fix it. While the config file has an
error, no notifications are posted.

## Updates

At its first start the panel asks **Update this panel by itself?** and keeps the answer in
`~/.config/claude-sidebar/updates.json`. The `updates` key, when set, wins over the answer and the question is not
asked:

| Value | What the panel does |
|---|---|
| `"auto"` | Asks GitHub for the latest release every 6 hours. With Homebrew it runs `brew update` and `brew upgrade --cask iterm-claude-sidebar`, then iTerm2 starts it again; with a clone it shows the version with an **Update now** button |
| `"notify"` | Asks GitHub every 6 hours and shows the version with an **Update now** button |
| `"off"` | Never asks GitHub |

Any other value counts as `"off"`, and the panel says so until you fix it. While the config file has an error,
updates are off too, so that a typo never turns them on.

The first check comes a minute after the script starts, or 6 hours after the last check if that is later; when
GitHub does not answer, the next try is 10 minutes later. An upgrade is tried at most once every 6 hours, also
across restarts, and stopped after 30 minutes; its output goes to `~/.cache/claude-sidebar/update.log`. After it
the panel says **Updated to …** once. **Close** hides an update line for that version.

**Update now**, and **Try again** after a failure, install the latest release at once, whatever the mode and the
6 hours between attempts: with Homebrew as above, with a clone `git pull --ff-only`, after which the panel starts
again. Installed another way, the panel links the release instead.
