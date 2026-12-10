# FAQ

## The panel

### There is no Claude in View > Toolbelt

The script has not started: the Homebrew cask links it into AutoLaunch but cannot start it, and iTerm2 lists the
panel only once the script has registered it.

**Solution:** start it from **Scripts > AutoLaunch > claude_panel.py**, or quit and reopen iTerm2. If **Claude**
still does not appear, read the output of `claude_panel.py` in **Scripts > Manage > Console**, and check that
**Settings > General > Magic > Enable Python API** is on.

### The Toolbelt also shows Profiles, or does not open

iTerm2 shows its Profiles tool when you never picked Toolbelt tools. The first start of the panel unticks it and
opens the Toolbelt. It does neither if no window opened within 2 minutes, or if it could not read iTerm2's
settings, and later starts change nothing.

**Solution:** untick **Profiles** in **View > Toolbelt**, and open the Toolbelt with **View > Toolbelt > Show
Toolbelt** (⇧⌘B).

### The panel says "No Claude sessions in this window"

The panel matches sessions to the front window's tabs by terminal, using the list from `claude agents --json`.

**Solution:** run `claude agents --json` in a tab and check that it lists the session. If iTerm2 cannot find
`claude`, set `claude` in the [config](guide/configuration.md#keys). For a second account, add it under
[`[[accounts]]`](guide/configuration.md#accounts).

### The Claude panel is empty, or says "Panel not reachable"

The page cannot reach the script's server: the script is not running, or another program holds the port. The
panel is empty when you open it while the script is not running, and says **Panel not reachable** when the script
stopped while it was open.

**Solution:** start the script from **Scripts > AutoLaunch > claude_panel.py**. If it stops again, open
**Scripts > Manage > Console** and read the output of `claude_panel.py`. If the port is taken, set another `port`
in the config and restart the script.

### The panel shows `404 Not Found`

The Toolbelt still has the address of an earlier start of the script; each start makes a new one.

**Solution:** untick and tick **Claude** in **View > Toolbelt**.

### The panel says "Panel error: …" with a config file path

The config file cannot be parsed, a value has the wrong type, or `process` is not a valid regular
expression. The message names the file and the problem.

**Solution:** fix the file, starting from [`config.example.toml`](../config.example.toml). The panel picks up the
fix on the next refresh.

### The panel says "Panel error: …" with a function and line, or an error type

A refresh failed, or a reload of edited code failed. A failed reload is not retried until the file changes again.

**Solution:** if you edited `claude_sidebar.py`, fix the error and save. Otherwise update
([how](guide/setup.md#update)) and, if the error stays, open an issue with the message.

### The script stops at start with an import error in the Console

`claude_panel.py` loads `claude_sidebar.py` from the folder its symlink points to. A copy in AutoLaunch finds no
`claude_sidebar.py` next to it, and a link you made by hand to a Homebrew folder breaks when an upgrade deletes it.

**Solution:** delete the copy or link and run `brew reinstall --cask iterm-claude-sidebar`, or, with a clone, link
the launcher as in [Setup](guide/setup.md#install).

### `brew install` says `claude_panel.py` is not from this cask

AutoLaunch already has a `claude_panel.py` that the cask did not make, such as a link to a clone, and the cask
never replaces it.

**Solution:** keep it to run the panel from there, or delete it and run `brew reinstall --cask
iterm-claude-sidebar`.

## Cards

### No pull request on the card

`gh` is missing or not logged in, the branch is `main` or `master`, or the branch has no pull request. The lookup
runs at most every 2 minutes per branch.

**Solution:** run `gh auth login`, or set `gh` in the config.

### The card shows the wrong folder or branch

The session started in a parent folder and works in a repository below it.

**Solution:** have a status-line script write the repository's path, see
[Repository of a session](guide/integrations.md#repository-of-a-session), or use a [board](guide/integrations.md#board).

### A 💬 notification does not go away

Notifications stay until you type a prompt or a `!` command in that session. **Mark read** hides them only in the
panel.

**Solution:** type in the session, or press **Mark read**.

### No macOS notification appears

The panel has iTerm2 post the notification, by sending it an escape sequence in the session's terminal. iTerm2
only posts it if the session's profile allows alerts from escape sequences, and macOS only shows it if iTerm2 may
send notifications. The notification is also skipped for the tab you are looking at, for a session that was
already waiting when the panel started, and when the config has `notifications = false`.

**Solution:** in **Settings > Profiles > Terminal > Notifications** (for the profile the session uses), tick
**Notification Center alerts**, then press **Filter Alerts** and tick **Send escape sequence-generated alerts**.
In macOS **System Settings > Notifications > iTerm2**, allow notifications. If it still fails, read the output of
`claude_panel.py` in **Scripts > Manage > Console**.

### A worker is red

The subagent or Codex run has written nothing for 5 minutes: it may be stuck, or waiting on a long command.

**Solution:** open the session and check the worker.

## Settings and updates

### A config change did not apply

Changes apply on the next refresh, except `port`. An unknown `language` falls back to `en`.

**Solution:** for `port`, restart the script. Check the spelling of `language`: `en`, `it`, `fr` or `de`.

### How does the panel update itself?

If you answered **Update by itself**, or the config says `updates = "auto"`, it asks GitHub for the latest release
every 6 hours. With Homebrew it then runs `brew upgrade` in the background: the panel disappears for a few
seconds, iTerm2 starts the new version, and the panel says **Updated to …**. With a clone, or with
`updates = "notify"`, it says that a version is available: **Update now** runs `brew upgrade`, or `git pull` in a
clone, and the panel starts again with the new version. See [Updates](guide/configuration.md#updates).

### An update failed, or the panel did not come back after one

The panel says **Could not update to …** when `brew` or `git pull` failed: the details are in
`~/.cache/claude-sidebar/update.log`, and **Try again** runs the update once more. If the panel is empty or says
**Panel not reachable** after an update, iTerm2 did not start it again, for example because macOS refused to let
it run the AppleScript that does it.

**Solution:** start the panel from **Scripts > AutoLaunch > claude_panel.py**, or update by hand with
`brew upgrade --cask iterm-claude-sidebar`. If macOS asks whether iTerm2 may control iTerm2, allow it.

### Do my settings survive an update?

Yes. The config file lives in `~/.config/claude-sidebar/`, outside the clone and Homebrew's folders, so neither
`git pull` nor `brew upgrade` touches it.

### How do I update?

The panel updates itself if you agreed when it asked; otherwise press **Update now** when it says a version is
available. By hand, `brew upgrade --cask iterm-claude-sidebar`, and the panel starts again with the new version;
with a clone, `git -C ~/iterm-claude-sidebar pull`, then restart the script. See [Update](guide/setup.md#update).

### The panel is empty after `brew upgrade`

From 0.3.1 the running panel starts the new version itself once brew linked it, in a few seconds. A panel older
than 0.3.1 only stops, and Homebrew cannot start it again. The panel also stays empty if macOS refused to let
iTerm2 run the AppleScript that starts it.

**Solution:** start it from **Scripts > AutoLaunch > claude_panel.py**.

### I installed 0.1.0 with `brew install filnik/tap/iterm-claude-sidebar`

0.1.0 was a formula; later versions are a cask, which also links the launcher.

**Solution:** run `brew uninstall iterm-claude-sidebar`, then `brew install --cask filnik/tap/iterm-claude-sidebar`.
The cask replaces the link you made to the formula.

## Privacy

### What does the panel send, and to whom?

No telemetry. It calls `gh pr view` for the branches it shows, which talks to GitHub, and reads the board URL if you
set one. If you agreed to updates, every 6 hours it asks `api.github.com` for the latest release's version, sending
nothing else, and runs `brew` to upgrade. **Update now** in a clone runs `git pull` from the clone's remote.
Everything else is local: `claude agents --json`, `ps`, `lsof`, `git`,
`curl`, `defaults` (two iTerm2 settings, read at start), `osascript` after an upgrade, and the Claude Code and Codex
transcripts. Details: [local server](development.md#local-server).

### Can other programs read my sessions through the panel?

Not without the secret token in the panel's address, which only iTerm2 gets. Programs running as your own user
can read that token, as they can read your transcripts.

## Uninstall

### How do I remove it?

Run `brew uninstall --cask iterm-claude-sidebar`, which stops the panel and deletes its AutoLaunch link. With a
clone, delete the link, restart iTerm2 and delete the clone. iTerm2 keeps **Claude** in **View > Toolbelt** until
you delete its registry of script tools. See [Uninstall](guide/setup.md#uninstall).
