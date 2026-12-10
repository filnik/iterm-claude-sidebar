# Setup

## Install

1. In iTerm2, turn on **Settings > General > Magic > Enable Python API**.
2. Install the Python runtime, 3.11 or later: **Scripts > Manage > Install Python Runtime**. It includes the
   `iterm2` module; the panel needs nothing else outside the standard library.
3. Install the panel with Homebrew, which links its launcher into iTerm2's AutoLaunch folder:

   ```sh
   brew install --cask filnik/tap/iterm-claude-sidebar
   ```

   If a `claude_panel.py` that is not from the cask is already in AutoLaunch, the cask leaves it alone and says so.
   Or install with a clone, in any folder, and link the launcher yourself:

   ```sh
   git clone https://github.com/filnik/iterm-claude-sidebar.git ~/iterm-claude-sidebar
   mkdir -p "$HOME/Library/Application Support/iTerm2/Scripts/AutoLaunch"
   ln -s ~/iterm-claude-sidebar/claude_panel.py "$HOME/Library/Application Support/iTerm2/Scripts/AutoLaunch/claude_panel.py"
   ```

4. Start it once from **Scripts > AutoLaunch > claude_panel.py**, or quit and reopen iTerm2. Homebrew cannot
   start it for you, and until it runs there is no **Claude** in **View > Toolbelt**. iTerm2 starts it by itself
   at every launch from then on.
5. The first start opens the Toolbelt of the front window with **Claude** ticked. If you never picked Toolbelt
   tools, it also unticks **Profiles**, which iTerm2 shows by default, so the panel shows alone. Later starts
   leave the Toolbelt as you set it. Show or hide it with **View > Toolbelt > Show Toolbelt** (⇧⌘B) and pick its
   tools in **View > Toolbelt**; the Toolbelt is not in iTerm2's **Settings**. With no window open, the first
   start waits up to 2 minutes for one; after that, the Console of `claude_panel.py` says what it could not do,
   and you open the Toolbelt from the menu.

With a clone, link the launcher, do not copy it: `claude_panel.py` loads `claude_sidebar.py` from the folder its
symlink resolves to.

## Update

The panel updates itself if you agreed when it asked, or if the config says `updates = "auto"`. Otherwise, when
it says that a version is available, **Update now** installs it, and the panel starts again: see
[Updates](configuration.md#updates). Updating by hand:

With Homebrew:

```sh
brew upgrade --cask iterm-claude-sidebar
```

The upgrade links the new version, and the panel starts again with it. A panel older than 0.3.1 stops instead:
start it from **Scripts > AutoLaunch > claude_panel.py**.

With a clone:

```sh
git -C ~/iterm-claude-sidebar pull
```

Then restart the script: **Scripts > Manage > Console**, select `claude_panel.py`, **Restart**. The symlink
needs no change.

## What applies at once and what needs a restart

The panel reloads `claude_sidebar.py` and the config file on the next refresh after either changes, and the page
reloads itself. A restart of the script is needed for:

- a new `port`;
- changes to `serve()` or `main()` in `claude_sidebar.py`, or to `claude_panel.py`.

An update can touch any of them, which is why [Update](#update) always restarts. Details:
[live reload](../development.md#live-reload).

## Uninstall

1. With Homebrew, run `brew uninstall --cask iterm-claude-sidebar`: it stops the panel and deletes the link.
   With a clone, delete the link
   (`rm "$HOME/Library/Application Support/iTerm2/Scripts/AutoLaunch/claude_panel.py"`), quit and reopen iTerm2,
   then delete the clone.
2. iTerm2 remembers the tools that scripts registered, so **Claude** stays in **View > Toolbelt** and shows an
   unreachable page. To remove it, quit iTerm2 and run
   `defaults delete com.googlecode.iterm2 NoSyncDynamicTools`. This also forgets the panels of other scripts,
   which come back when those scripts start again. A later install then counts as a first start again.
3. If you made them, delete `~/.config/claude-sidebar` and `~/.cache/claude-sidebar`.
