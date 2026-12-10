# <img src="docs/img/icon.png" width="40" align="absmiddle" alt=""> iterm-claude-sidebar

An iTerm2 Toolbelt panel that lists the Claude Code sessions of the front window, with their subagents, Codex
runs, branch, pull request and listening ports, and posts a macOS notification when a session waits for you.

[![Donate with PayPal](https://img.shields.io/badge/Donate-PayPal-0070BA?style=for-the-badge&logo=paypal&logoColor=white)](https://paypal.me/screenunix)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/hero-dark.png">
  <img src="docs/img/hero-light.png" alt="The Claude panel in iTerm2's Toolbelt, listing Claude Code sessions, with the macOS notification for the one that is waiting">
</picture>

One Python module, run by iTerm2's Python runtime, serves the panel on `127.0.0.1` and refreshes it every 2 s.

## Features

- One card per Claude Code session in the front window, newest first: working, idle or waiting for you. Click
  a card to bring its tab to the front.
- Title, folder, model, the tool running now and the time since the last activity.
- Branch and pull request state from `gh`, and the TCP ports the session's processes listen on.
- Running subagents and `codex exec` runs, each with its current step; red after 5 minutes without activity.
- A macOS notification when a session starts waiting for you, for a permission or an answer, in any iTerm2
  window and with no hook to set up; click it to bring back that tab. The tab you are looking at stays quiet.
- 💬 on the card for alerts written by your own hooks, notified the same way, and an optional stage label from a
  board tool.
- Updates itself, if you agree when the panel asks: a look at GitHub's latest release every 6 hours, and with
  Homebrew the upgrade and restart on its own. Otherwise an **Update now** button installs a new version.
- Several Claude Code accounts; English, Italian, French or German.

## Requirements

- macOS with [iTerm2](https://iterm2.com) and **Settings > General > Magic > Enable Python API** turned on.
- iTerm2's Python runtime 3.11 or later (**Scripts > Manage > Install Python Runtime**); nothing else to install.
- A Claude Code version with `claude agents --json`, which the panel uses to list sessions.
- Optional: [GitHub CLI](https://cli.github.com) `gh`, logged in, for pull requests; the Codex CLI, for Codex runs.

## Install

1. Install the panel, which links its launcher into iTerm2's AutoLaunch folder:

   ```sh
   brew install --cask filnik/tap/iterm-claude-sidebar
   ```

   Without Homebrew, clone the repository to any folder and link the launcher from there:

   ```sh
   git clone https://github.com/filnik/iterm-claude-sidebar.git ~/iterm-claude-sidebar
   mkdir -p "$HOME/Library/Application Support/iTerm2/Scripts/AutoLaunch"
   ln -s ~/iterm-claude-sidebar/claude_panel.py "$HOME/Library/Application Support/iTerm2/Scripts/AutoLaunch/claude_panel.py"
   ```

2. **Start it once**: **Scripts > AutoLaunch > claude_panel.py**, or quit and reopen iTerm2. Homebrew cannot
   start it for you, and until it runs there is no **Claude** in iTerm2's menus. iTerm2 starts it by itself at
   every launch from then on.
3. The first start opens the Toolbelt with the panel. If you never picked Toolbelt tools, it also hides
   **Profiles**, which iTerm2 shows by default. Later, show or hide the Toolbelt with **View > Toolbelt > Show
   Toolbelt** (⇧⌘B) and pick its tools in **View > Toolbelt**. The panel is not in **Settings**.

More: [setup](docs/guide/setup.md).

## Update

At its first start the panel asks whether to update itself. If you agree, it asks GitHub for the latest release
every 6 hours; with Homebrew it runs `brew upgrade` and starts again on its own, and says **Updated to …**. With a
clone, or with `updates = "notify"` in the config, it says that a version is available, with an **Update now**
button that installs it. The config's `updates` key overrides the answer.

By hand: `brew upgrade --cask iterm-claude-sidebar`, and the panel starts again with the new version; one older
than 0.3.1 stops instead, so start it from **Scripts > AutoLaunch > claude_panel.py**. With a clone, `git pull`,
then restart the script: **Scripts > Manage > Console**, select `claude_panel.py`, **Restart**. Automatic updates
start from 0.3.0: 0.2.0 and older need one update by hand.

## Configuration

The panel reads `~/.config/claude-sidebar/config.toml`, or the file in `CLAUDE_SIDEBAR_CONFIG`. Every key is
optional; copy [`config.example.toml`](config.example.toml) to start. Changes apply on the next refresh, except
`port`, which needs a restart. Every key, accounts and languages: [configuration](docs/guide/configuration.md).

## Privacy

- The server listens on `127.0.0.1` only, and every request needs a secret token that only iTerm2 gets.
- No telemetry. The only network traffic is `gh pr view` to GitHub, the board URL if you set one, and, only if
  you agree to updates, a request every 6 hours for the latest release's version (`api.github.com`), plus `brew`
  when it upgrades the panel. **Update now** in a clone runs `git pull` from the clone's remote.
- Locally it runs `claude`, `ps`, `lsof`, `git`, `gh`, `curl` and `defaults` (to read two iTerm2 settings at
  start), `brew` and `osascript` for an update, and reads Claude Code and Codex transcripts.
- Details: [local server](docs/development.md#local-server). Vulnerabilities: [SECURITY.md](SECURITY.md).

## FAQ

**There is no Claude in View > Toolbelt.** The panel has not started yet: Homebrew links it but cannot start it.
**Solution:** start it from **Scripts > AutoLaunch > claude_panel.py**, or quit and reopen iTerm2.

**The panel says "No Claude sessions in this window".** It matches sessions to the front window's tabs by
terminal. **Solution:** check that `claude agents --json` lists them, or set `claude` in the config.

**No pull request on the card.** `gh` is missing or not logged in. **Solution:** run `gh auth login`, or set
`gh` in the config.

**The Claude panel is empty, or says "Panel not reachable".** The script is not running, or another program holds
the port. **Solution:** start it from **Scripts > AutoLaunch > claude_panel.py**; if it stops again, see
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
