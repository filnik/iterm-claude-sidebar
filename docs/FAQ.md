# FAQ

## The panel

### The panel says "No Claude sessions in this window"

The panel matches sessions to the front window's tabs by terminal, using the list from `claude agents --json`.

**Solution:** run `claude agents --json` in a tab and check that it lists the session. If iTerm2 cannot find
`claude`, set `claude` in the [config](guide/configuration.md#keys). For a second account, add it under
[`[[accounts]]`](guide/configuration.md#accounts).

### The panel says "Panel not reachable"

The page cannot reach the script's server: the script is not running, or another program holds the port.

**Solution:** open **Scripts > Manage > Console** and read the output of `claude_panel.py`; restart it there. If
the port is taken, set another `port` in the config and restart the script.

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
`claude_sidebar.py` next to it, and a link to a versioned Homebrew folder breaks when an upgrade's cleanup deletes
that folder.

**Solution:** replace the copy with the symlink from [Setup](guide/setup.md#install).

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

### A worker is red

The subagent or Codex run has written nothing for 5 minutes: it may be stuck, or waiting on a long command.

**Solution:** open the session and check the worker.

## Settings and updates

### A config change did not apply

Changes apply on the next refresh, except `port`. An unknown `language` falls back to `en`.

**Solution:** for `port`, restart the script. Check the spelling of `language`: `en`, `it`, `fr` or `de`.

### Do my settings survive an update?

Yes. The config file lives in `~/.config/claude-sidebar/`, outside the clone and Homebrew's folders, so neither
`git pull` nor `brew upgrade` touches it.

### How do I update?

`brew upgrade iterm-claude-sidebar`, or `git -C ~/iterm-claude-sidebar pull` for a clone, then restart the
script. See [Update](guide/setup.md#update).

### The panel still shows the old version after `brew upgrade`

The running script keeps the version it started with until it restarts; live reload does not follow an upgrade.

**Solution:** **Scripts > Manage > Console**, select `claude_panel.py`, **Restart**.

## Privacy

### What does the panel send, and to whom?

No telemetry. It calls `gh pr view` for the branches it shows, which talks to GitHub, and reads the board URL if
you set one. Everything else is local: `claude agents --json`, `ps`, `lsof`, `git`, `curl` and the Claude Code
and Codex transcripts. Details: [local server](development.md#local-server).

### Can other programs read my sessions through the panel?

Not without the secret token in the panel's address, which only iTerm2 gets. Programs running as your own user
can read that token, as they can read your transcripts.

## Uninstall

### How do I remove it?

Delete the AutoLaunch link, restart iTerm2, then run `brew uninstall iterm-claude-sidebar` or delete the clone.
See [Uninstall](guide/setup.md#uninstall).
