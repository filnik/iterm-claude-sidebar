# Setup

## Install

1. In iTerm2, turn on **Settings > General > Magic > Enable Python API**.
2. Install the Python runtime, 3.11 or later: **Scripts > Manage > Install Python Runtime**. It includes the
   `iterm2` module; the panel needs nothing else outside the standard library.
3. Install the panel and link its launcher into iTerm2's AutoLaunch folder, with Homebrew:

   ```sh
   brew install filnik/tap/iterm-claude-sidebar
   mkdir -p "$HOME/Library/Application Support/iTerm2/Scripts/AutoLaunch"
   ln -s "$(brew --prefix)/opt/iterm-claude-sidebar/libexec/claude_panel.py" "$HOME/Library/Application Support/iTerm2/Scripts/AutoLaunch/claude_panel.py"
   ```

   or with a clone, in any folder:

   ```sh
   git clone https://github.com/filnik/iterm-claude-sidebar.git ~/iterm-claude-sidebar
   mkdir -p "$HOME/Library/Application Support/iTerm2/Scripts/AutoLaunch"
   ln -s ~/iterm-claude-sidebar/claude_panel.py "$HOME/Library/Application Support/iTerm2/Scripts/AutoLaunch/claude_panel.py"
   ```

4. Start it once from **Scripts > AutoLaunch > claude_panel.py**. iTerm2 starts it by itself at every launch
   from then on.
5. Open **View > Show Toolbelt** and tick **Claude** in **View > Toolbelt**.

Link the launcher, do not copy it: `claude_panel.py` loads `claude_sidebar.py` from the folder its symlink
resolves to. With Homebrew, link the `opt` path above, not a path with a version number in it: `opt` follows
every upgrade, while a versioned folder is deleted by the cleanup after the next upgrade.

## Update

With Homebrew:

```sh
brew upgrade iterm-claude-sidebar
```

With a clone:

```sh
git -C ~/iterm-claude-sidebar pull
```

Then restart the script: **Scripts > Manage > Console**, select `claude_panel.py`, **Restart**. The symlink
needs no change. If the panel then shows `404 Not Found`, untick and tick **Claude** in **View > Toolbelt**.

After `brew upgrade` the restart is the only way to the new version: the running script keeps the files of
the old version's folder, which live reload watches, and Homebrew's cleanup deletes that folder; until the
restart, the panel keeps serving the old version.

## What applies at once and what needs a restart

The panel reloads `claude_sidebar.py` and the config file on the next refresh after either changes, and the page
reloads itself. A restart of the script is needed for:

- a new `port`;
- changes to `serve()` or `main()` in `claude_sidebar.py`, or to `claude_panel.py`.

An update can touch any of them, which is why [Update](#update) always restarts. Details:
[live reload](../development.md#live-reload).

## Uninstall

1. Delete the link: `rm "$HOME/Library/Application Support/iTerm2/Scripts/AutoLaunch/claude_panel.py"`.
2. Quit and reopen iTerm2: without the link, the panel no longer starts.
3. Run `brew uninstall iterm-claude-sidebar`, or delete the clone.
4. If you made them, delete `~/.config/claude-sidebar` and `~/.cache/claude-sidebar`.
