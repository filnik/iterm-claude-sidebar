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
`/usr/sbin/lsof`, `/usr/bin/curl` and `/usr/bin/defaults` by these paths, and `claude` and `gh` as configured.

## Tests

```sh
python3 -m unittest -v test_claude_sidebar
```

They need Python 3.11 or later and no iTerm2: they point `CLAUDE_SIDEBAR_CONFIG` at `/dev/null`, so the
machine's own config is never read, and they fake the commands the panel runs.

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

1. Move the `Unreleased` notes in [CHANGELOG.md](../CHANGELOG.md) under the new version and today's date, and
   commit.
2. Tag the commit, push the tag and publish a GitHub release for it, with that version's changelog section as
   the notes (example for 0.1.0):

   ```sh
   git tag -a v0.1.0 -m v0.1.0
   git push origin main v0.1.0
   gh release create v0.1.0 --verify-tag --title v0.1.0 \
     --notes "$(awk '/^## \[0\.1\.0\]/{f=1;next} /^(## |\[)/{f=0} f' CHANGELOG.md)"
   ```

3. In the tap, [filnik/homebrew-tap](https://github.com/filnik/homebrew-tap), set `version` in
   `Casks/iterm-claude-sidebar.rb` to the new tag's version and `sha256` to its tarball's checksum
   (`curl -sL <url> | shasum -a 256`), run `brew audit --cask --strict --online filnik/tap/iterm-claude-sidebar`,
   then commit and push. The tap's CI runs `brew style`, the audit and `brew livecheck` again, and installs and
   uninstalls the cask.

## Contributing

Small pull requests with a test are welcome. Run the tests before opening one; the CI runs them again.
