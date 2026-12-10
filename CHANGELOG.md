# Changelog

All notable changes to this project are documented in this file. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.4.0] - 2026-12-11

### Added

- The panel posts a macOS notification, through iTerm2, when a Claude session starts waiting for you and when a
  hook writes a new alert, for sessions in any iTerm2 window and with no hook needed for the first. Not for the tab
  you are looking at, and not for what was already there when the panel started. `notifications = false` in the
  config turns it off.

### Fixed

- **Update now** in a clone starts the panel again after `git pull`, as with Homebrew, so changes to `main()`,
  `serve()` and the launcher apply too; it relied on live reload, which leaves them out.

## [0.3.2] - 2026-12-10

### Added

- **Update now** on the line that says a version is available, and **Try again** on the one that says an update
  failed: they install the release at once, with `brew upgrade` or, in a clone, `git pull`, instead of showing the
  command to run.

### Fixed

- An automatic update no longer fails when `~/.cache/claude-sidebar` does not exist yet, as on a Mac where the
  panel never wrote a log: it makes the folder. With 0.3.0 and 0.3.1 the first attempt fails, saying **Could not
  update to …**, and the next one, 6 hours later, works.

## [0.3.1] - 2026-12-10

### Fixed

- After a `brew upgrade` made by hand, the panel starts again with the new version, instead of staying empty
  until you started it from the Scripts menu. The cask now sends the running panel `SIGUSR1`, and the panel has
  iTerm2 start the new version; a panel older than 0.3.1 still stops. **Panel not reachable** now also says how
  to start the panel.
- The tests no longer reload the module halfway through: their config was `/dev/null`, whose modification time
  changes whenever something writes to it.

## [0.3.0] - 2026-12-10

### Added

- The panel updates itself. At its first start it asks whether it may; if you agree, it asks GitHub for the latest
  release every 6 hours and, with Homebrew, runs `brew upgrade` and has iTerm2 start it again, then says
  **Updated to …**. With a clone, or with `updates = "notify"`, it shows the command to run; `updates = "off"`
  never asks GitHub. The new `updates` config key overrides the answer. 0.2.0 needs one update by hand.

## [0.2.0] - 2026-12-09

### Added

- The first start opens the Toolbelt with the panel and, if you never picked Toolbelt tools, unticks the Profiles
  tool that iTerm2 shows by default. It waits up to 2 minutes for a window; later starts leave the Toolbelt as you
  set it.

### Changed

- The README's install steps say that the panel must be started once, from **Scripts > AutoLaunch** or by
  reopening iTerm2, and where to find it: **View > Toolbelt**, not **Settings**. The FAQ covers a missing
  **Claude** item and the Profiles tool, and the uninstall steps how to remove **Claude** from
  **View > Toolbelt**.
- Homebrew installs a cask instead of a formula: `brew install --cask filnik/tap/iterm-claude-sidebar` links the
  launcher into iTerm2's AutoLaunch folder, `brew upgrade` stops the panel and links the new version, and
  `brew uninstall` stops the panel and deletes the link. A `claude_panel.py` the cask did not make is left alone.
  From the 0.1.0 formula: `brew uninstall iterm-claude-sidebar`, then install the cask.

## [0.1.0] - 2026-12-09

### Added

- iTerm2 Toolbelt panel that lists the Claude Code sessions of the front window, with their subagents, Codex
  runs, branch, pull request, listening ports and pending notifications.
- Config file (TOML) for accounts, language (English, Italian, French, German), the `claude` and `gh` binaries,
  port, notification and status-line folders, and an optional stage board.
- Local server bound to `127.0.0.1` with a per-start secret token in the URL, `Host` and `Origin` checks,
  anti-framing headers and request limits.
- Live reload of the panel's code and config without restarting the script.
- Install with Homebrew: `brew install filnik/tap/iterm-claude-sidebar`.
- User guide, FAQ and development notes under `docs/`; unit tests and a read-only CI workflow; Dependabot
  updates for the pinned GitHub Actions.

[Unreleased]: https://github.com/filnik/iterm-claude-sidebar/compare/v0.4.0...HEAD
[0.4.0]: https://github.com/filnik/iterm-claude-sidebar/releases/tag/v0.4.0
[0.3.2]: https://github.com/filnik/iterm-claude-sidebar/releases/tag/v0.3.2
[0.3.1]: https://github.com/filnik/iterm-claude-sidebar/releases/tag/v0.3.1
[0.3.0]: https://github.com/filnik/iterm-claude-sidebar/releases/tag/v0.3.0
[0.2.0]: https://github.com/filnik/iterm-claude-sidebar/releases/tag/v0.2.0
[0.1.0]: https://github.com/filnik/iterm-claude-sidebar/releases/tag/v0.1.0
