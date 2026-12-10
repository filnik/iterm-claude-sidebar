# Development

## Layout

| File | Role |
|---|---|
| `claude_panel.py` | AutoLaunch entry point: puts the folder its symlink resolves to on `sys.path` and runs `claude_sidebar.main` |
| `claude_sidebar.py` | Everything else: config, data collection, the page (HTML, CSS and JS in `PAGE_TEMPLATE`), the local server |
| `test_claude_sidebar.py` | Unit tests |
| `config.example.toml` | Every config key with its default; a test checks that it loads |
| `CHANGELOG.md` | Changes per release |
| `.github/workflows/test.yml` | CI: the tests on every push to `main` and every pull request |
| `.github/dependabot.yml` | Weekly updates of the GitHub Actions, which the CI pins by commit SHA |

The panel uses only the standard library and the `iterm2` module. It calls `/usr/bin/git`, `/bin/ps`,
`/usr/sbin/lsof`, `/usr/bin/curl`, `/usr/bin/defaults`, `/bin/sh` and `/usr/bin/osascript` by these paths,
`claude` and `gh` as configured, and `brew` from `PATH` or the usual Homebrew folders.

## Tests

```sh
python3 -m unittest -v test_claude_sidebar
```

They need Python 3.11 or later and no iTerm2: they point `CLAUDE_SIDEBAR_CONFIG` at a file that does not exist,
so the machine's own config is never read, and they fake the commands the panel runs. Not `/dev/null`: its
modification time changes whenever something writes to it, and live reload would then reload the module and drop
what a test patched.

## How a refresh works

The page asks `/api` every 2 seconds; the server builds a snapshot at most every 1.5 seconds and serves the
cached one in between. A snapshot:

1. runs `claude agents --json` for each account, `ps` for the process table, and reads the ttys of the front
   window's sessions through the iTerm2 API;
2. keeps the Claude sessions whose process runs on one of those ttys;
3. reads the tail (256 KB) of each transcript for the model, the current tool and the last prompt, and the
   subagent logs next to it;
4. finds `codex exec` processes below the session and their rollout files with `lsof`;
5. reads the branch with `git`, the listening ports with `lsof`, and the pull request from a `gh` lookup that
   runs in the background at most every 2 minutes per branch.

Every command is killed after 10 seconds. Caches that no snapshot used are dropped every 10 minutes. An exception
becomes `Panel error: …` with the function and line, instead of stopping the script.

## First start

After it starts the server and before it registers the panel, `main()` reads iTerm2's settings with
`defaults read com.googlecode.iterm2`:

- `NoSyncDynamicTools`, iTerm2's registry of script tools: without the panel's identifier
  (`io.github.filnik.claude-sidebar`) as a key, this is the first start. Registering adds it, so later starts,
  and reinstalls, are not first starts.
- Only on the first start, `ToolbeltTools`, the ticked tools: unset means the user never picked any, and iTerm2
  shows Profiles by default.

A setting that cannot be read (`defaults` fails, is missing or takes more than 3 seconds) counts as "not the first
start", so a slow machine never changes a Toolbelt the user set up. Registering a new tool ticks it by itself. On
the first start `open_toolbelt()` then unticks **View > Toolbelt > Profiles** (only if `ToolbeltTools` was unset)
and ticks **Show Toolbelt**, through the main menu items `Toolbelt.Profiles` and `Show Toolbelt` of the iTerm2 API.
These items are disabled with no window open, so each step waits up to 2 minutes for one. A step that still fails,
or leaves the item unchanged, is printed to the script's Console and skipped; the panel works all the same.

## Updates

The panel's version is `VERSION` in `claude_sidebar.py`; a test checks that it is the newest version in
[CHANGELOG.md](../CHANGELOG.md). `main()` starts `update_loop()` as a task and returns: `iterm2.run_forever` ends
the script when iTerm2 quits only once `main()` has returned. The loop runs a round every 30 seconds with the code
`live()` loaded, and keeps its state in `~/.config/claude-sidebar/updates.json`:

1. `update_start()`, once: if `VERSION` is newer than the `seen` version, the panel says **Updated to …**; then
   `seen` becomes `VERSION`. The last check's `latest` is shown again, and the first check is due a minute later,
   or 6 hours after the last `checked`.
2. `update_tick()`: nothing while the mode is `ask` or `off`. The mode is `off` while the config has an error or a
   wrong `updates`; else it is the config's `updates`, else the `consent` the page stored with a POST to
   `/updates/auto` or `/updates/off`. When a check is due, `curl` asks
   `api.github.com/repos/filnik/iterm-claude-sidebar/releases/latest` for `tag_name`: the next check is 6 hours
   later, or 10 minutes if GitHub did not answer.
3. In `auto` mode, with the module in the cask's folder (`/Caskroom/iterm-claude-sidebar/`), a newer release and
   no attempt in the last 6 hours, `update_tick()` reads the state again (the user may have answered meanwhile),
   stores the attempt, and `install_update()` runs `UPDATER` with `/bin/sh` in a new session, its output in
   `~/.cache/claude-sidebar/update.log`, for at most 30 minutes. It runs `brew update` and
   `brew upgrade --cask iterm-claude-sidebar`. If the AutoLaunch link then points elsewhere (brew upgraded) or
   the panel is gone (a cask before 0.3.1 stopped it), it stops the panel if needed and asks iTerm2 with
   AppleScript, `launch API script named "AutoLaunch/claude_panel.py"`, to start it again (`RELAUNCH`, which
   first waits up to 5 seconds for the panel to free its port). The launcher's path and name reach `UPDATER` in
   environment variables, never as arguments: the postflight's `pkill -f` signals every process whose command
   line ends with the launcher, and must never find `UPDATER`.
4. If the panel is still running when `UPDATER` ends, brew upgraded nothing: a non-zero exit or a timeout shows
   **Could not update to …**, and exit 0 (the tap does not have the release yet) leaves the release to the next
   attempt.

An upgrade made by hand restarts the panel too. The cask's postflight sends `SIGUSR1` to every process whose
command line ends with the launcher, after it linked the new version. The panel handles it with
`restart_after_upgrade()`, which runs `RESTARTER` detached: the same `RELAUNCH`, so iTerm2 starts the version
the link now points to. A panel older than 0.3.1 does not handle `SIGUSR1` and stops, as with the `SIGTERM` the
postflight sent before. In the panel's own update brew runs under the panel, and `pgrep` and `pkill` skip their
ancestors: the postflight finds the panel only with `pgrep -a`, sends nothing and says that the update starts the
new version, which `UPDATER` does. The panel would ignore the signal then anyway. The page in the Toolbelt
follows the new address by itself: iTerm2 loads the URL the new start registers.

The page's **Update now** (on an `available` line) and **Try again** (on a `failed` one) POST `/updates/now`:
`update_now()` records the attempt and runs `install_update()`, or `pull_update()` in a clone, as a task of the
server's loop, past the 6 hours between attempts. `pull_update()` runs `git pull --ff-only` with
`GIT_TERMINAL_PROMPT=0` for at most 2 minutes, then `restart_after_upgrade()`, as after brew: live reload alone
would leave out changes to `main()`, `serve()` and the launcher. The line has `install: true`
only with brew or a clone; elsewhere it carries the release URL as `command`.

`/api` returns `{"rows": <the cards or an error>, "update": <the update line>}`; the page handles a server
started before the update line, which returns the cards alone. `/updates/` needs the same POST, header and Origin
as `/activate`.

## Notifications

`main()` also starts `notify_loop()`, which every 5 seconds runs `notify_round()` with the code `live()` loaded.
Unlike a snapshot, it looks at the sessions of every iTerm2 window, so it does not depend on the page or on how
many pages poll. A round runs `claude agents --json` and `ps` as a snapshot does, reads each iTerm2 session's
`tty`, and reads the alert files with `pending_alerts(..., remove=False)`, which leaves their deletion to the page.
It does nothing, and forgets what it saw, while `notifications` is false or the config has an error.

`due_notifications()` decides, without iTerm2: a Claude session whose status changes to `waiting` from another one,
or an alert newer than the panel's start and than the last one notified for that iTerm2 session, gives one
notification, unless that session is the focused one, which is marked as handled. A change to `waiting` is held for one round, and dropped when an alert was notified for that iTerm2 session from 10 seconds before the change until then: one event often gives both, and the alert says more. A session first seen waiting is
not news. A session missing from the listing (a failed `claude agents --json`) keeps its last status for a minute. Alerts are tracked as (`at`, text) pairs per iTerm2 session, kept while the alert file and the session exist. The state (`_notified`) survives live reloads, not restarts. `post_notification()` injects OSC 9 into the
session with `async_inject`, with the text from `notification_text()`, which replaces C0, DEL and C1 controls with
spaces and cuts it to 180 characters; a failure is printed to the Console and skipped.

## Live reload

Every request to the server calls `live()`. It compares the modification times of `claude_sidebar.py` and the
config file with those loaded, and on a change runs `importlib.reload` on the module. The request is then
served by the new module's page, request checks and snapshot, and its `X-Version` header changes, so the page
reloads itself.

- A reload that fails is not retried until the next change; its error shows in the panel as `Panel error: …`.
- State that must survive a reload (the last reload's error, each session's last prompt time) is kept with
  `globals().setdefault`.
- The running server, its handler and the iTerm2 registration were made by the module loaded at start, so
  changes to `serve()`, `main()` or `claude_panel.py`, and a new `port`, need a restart of the script:
  **Scripts > Manage > Console**, select `claude_panel.py`, **Restart**.

## Local server

The server listens on `127.0.0.1` only. Its `/api` returns the prompts, current commands and folders of your
sessions, so every request is checked:

- **Token**: each start makes a new secret, which only iTerm2 gets, in the panel's address. Requests whose path
  does not start with it get `404 Not Found`. Programs that can only reach local ports, such as other users' or
  sandboxed apps, cannot read `/api`. Programs running as your user can still read the token from iTerm2's
  preferences, as they can read the transcripts in `~/.claude`.
- **Host**: requests whose `Host` header is not `127.0.0.1:<port>` or `localhost:<port>` are refused, which
  blocks DNS rebinding.
- **Tab switching**: `/activate` accepts only a `POST` with the panel's custom header, and no foreign `Origin`,
  so other web pages cannot switch your tabs.
- Responses forbid framing and caching.

Reporting a vulnerability: [SECURITY.md](../SECURITY.md).

## Releasing

1. Move the `Unreleased` notes in [CHANGELOG.md](../CHANGELOG.md) under the new version and today's date, set
   `VERSION` in `claude_sidebar.py` to it (a test checks the two match), and commit.
2. Tag the commit and push the tag (example for 0.1.0):

   ```sh
   git tag -a v0.1.0 -m v0.1.0
   git push origin main v0.1.0
   ```

3. In the tap, [filnik/homebrew-tap](https://github.com/filnik/homebrew-tap), set `version` in
   `Casks/iterm-claude-sidebar.rb` to the new tag's version and `sha256` to its tarball's checksum
   (`curl -sL <url> | shasum -a 256`), run `brew audit --cask --strict --online filnik/tap/iterm-claude-sidebar`,
   then commit and push. The tap's CI runs `brew style`, the audit and `brew livecheck` again, and installs and
   uninstalls the cask. The cask's livecheck reads the tags, so the audit accepts the version before the release.
4. When the tap's CI passes, publish a GitHub release for the tag, with that version's changelog section as the
   notes:

   ```sh
   gh release create v0.1.0 --verify-tag --title v0.1.0 \
     --notes "$(awk '/^## \[0\.1\.0\]/{f=1;next} /^(## |\[)/{f=0} f' CHANGELOG.md)"
   ```

   The release comes last because every panel finds new versions through it: published before the tap has the
   version, it makes the panels in `"auto"` mode try an upgrade that finds nothing, and wait 6 hours to try again.
   With `/build-release` in Claude Code, an agent runs these steps and checks each one.

## Contributing

Small pull requests with a test are welcome. Run the tests before opening one; the CI runs them again.
