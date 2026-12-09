# <img src="docs/img/icon.png" width="40" align="absmiddle" alt=""> iterm-claude-sidebar

An iTerm2 Toolbelt panel that lists the Claude Code sessions of the front window, with their subagents, Codex
runs, branch, pull request, listening ports and notifications.

[![Donate with PayPal](https://img.shields.io/badge/Donate-PayPal-0070BA?style=for-the-badge&logo=paypal&logoColor=white)](https://paypal.me/screenunix)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/hero-dark.png">
  <img src="docs/img/hero-light.png" alt="The Claude panel in iTerm2's Toolbelt, listing Claude Code sessions">
</picture>

One Python module, run by iTerm2's Python runtime, serves the panel on `127.0.0.1` and refreshes it every 2 s.

## Features

- One card per Claude Code session in the front window, newest first: working, idle or waiting for you. Click
  a card to bring its tab to the front.
- Title, folder, model, the tool running now and the time since the last activity.
- Branch and pull request state from `gh`, and the TCP ports the session's processes listen on.
- Running subagents and `codex exec` runs, each with its current step; red after 5 minutes without activity.
- 💬 notifications written by your own hooks, and an optional stage label from a board tool.
- Several Claude Code accounts; English, Italian, French or German.

## Requirements

- macOS with [iTerm2](https://iterm2.com) and **Settings > General > Magic > Enable Python API** turned on.
- iTerm2's Python runtime 3.11 or later (**Scripts > Manage > Install Python Runtime**); nothing else to install.
- A Claude Code version with `claude agents --json`, which the panel uses to list sessions.
- Optional: [GitHub CLI](https://cli.github.com) `gh`, logged in, for pull requests; the Codex CLI, for Codex runs.

## Install

```sh
brew install filnik/tap/iterm-claude-sidebar
mkdir -p "$HOME/Library/Application Support/iTerm2/Scripts/AutoLaunch"
ln -s "$(brew --prefix)/opt/iterm-claude-sidebar/libexec/claude_panel.py" "$HOME/Library/Application Support/iTerm2/Scripts/AutoLaunch/claude_panel.py"
```

Without Homebrew, clone the repository to any folder and link the launcher from there:

```sh
git clone https://github.com/filnik/iterm-claude-sidebar.git ~/iterm-claude-sidebar
ln -s ~/iterm-claude-sidebar/claude_panel.py "$HOME/Library/Application Support/iTerm2/Scripts/AutoLaunch/claude_panel.py"
```

Start it once from **Scripts > AutoLaunch > claude_panel.py** (iTerm2 starts it by itself from then on), open
**View > Show Toolbelt** and tick **Claude** in **View > Toolbelt**. More: [setup](docs/guide/setup.md).

## Update

`brew upgrade iterm-claude-sidebar` or `git pull` in the clone, then restart the script: **Scripts > Manage >
Console**, select `claude_panel.py`, **Restart**. On `404 Not Found`, untick and tick **Claude** in the Toolbelt.

## Configuration

The panel reads `~/.config/claude-sidebar/config.toml`, or the file in `CLAUDE_SIDEBAR_CONFIG`. Every key is
optional; copy [`config.example.toml`](config.example.toml) to start. Changes apply on the next refresh, except
`port`, which needs a restart. Every key, accounts and languages: [configuration](docs/guide/configuration.md).

## Privacy

- The server listens on `127.0.0.1` only, and every request needs a secret token that only iTerm2 gets.
- No telemetry. The only network traffic is `gh pr view` to GitHub, and the board URL if you set one.
- Locally it runs `claude`, `ps`, `lsof`, `git`, `gh` and `curl`, and reads Claude Code and Codex transcripts.
- Details: [local server](docs/development.md#local-server). Vulnerabilities: [SECURITY.md](SECURITY.md).

## FAQ

**The panel says "No Claude sessions in this window".** It matches sessions to the front window's tabs by
terminal. **Solution:** check that `claude agents --json` lists them, or set `claude` in the config.

**No pull request on the card.** `gh` is missing or not logged in. **Solution:** run `gh auth login`, or set
`gh` in the config.

**The panel says "Panel not reachable".** The script is not running or the port is taken. **Solution:** see
**Scripts > Manage > Console**.

**The panel says "Panel error: …".** The config file or the code failed; the message names the file, or the
function and line. **Solution:** fix the config file it names; otherwise open an issue with the message.

More, including uninstall: [FAQ](docs/FAQ.md).

## Documentation and contributing

- [User guide](docs/README.md): setup, cards, configuration, notifications, board
- [FAQ](docs/FAQ.md)
- [Development](docs/development.md): layout, tests, live reload

Issues and small pull requests with a test are welcome; this is a one-maintainer project, so answers can take a
while. The panel is free; if it helps you, you can [donate with PayPal](https://paypal.me/screenunix), any amount.

## License

[MIT](LICENSE)
