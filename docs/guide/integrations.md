# Integrations

The panel reads three optional sources that other tools write. Each is a plain file or a JSON endpoint, so any
hook or script can feed it. A hook is needed only for the alerts you add yourself.

## Notifications

A hook appends one JSON object per line to `<alerts_dir>/<iTerm2 session id>.jsonl`:

```json
{"at": 1767225600, "text": "Waiting for your answer"}
```

- `at`: Unix time in seconds; `text`: the message. Lines without a valid `at` are skipped.
- The iTerm2 session id is the part of `$ITERM_SESSION_ID` after the colon.
- A new alert also posts a macOS notification at once, with the card's name and the `text`, unless you are looking
  at that tab ([how](panel.md#notifications)); alerts older than the panel's start are not notified. Turn this off
  with `notifications = false`. No hook is needed for the notification about a session that waits for you.
- An alert shows as 💬 on the session's card until you type a prompt or a `!` command in that session, or
  while you are looking at that tab. When none is left, the panel deletes the file, unless a hook appended to it
  meanwhile.

For example, from a Claude Code `Notification` hook:

```sh
dir=~/.cache/claude-sidebar/alerts && mkdir -p "$dir"
python3 -c 'import json, sys, time; print(json.dumps({"at": time.time(), "text": sys.argv[1]}))' \
  "Waiting for your answer" >> "$dir/${ITERM_SESSION_ID#*:}.jsonl"
```

## Repository of a session

Sessions often start in a parent folder and work in a repository below it. To show that repository's folder,
branch and pull request, a status-line script writes its absolute path to `<statusline_dir>/repo-<Claude session
id>`, a text file with one line. Claude Code passes the session id to the status-line command as `session_id` in
its JSON input. Without the file the panel uses the folder the session started in.

## Board

A board is any tool that tracks sessions through stages, such as a local dashboard. When `[board]` has a `url`
or a `process`, the panel reads its JSON every 4 seconds:

- from `url`, when set;
- otherwise from `http://127.0.0.1:<port><path>`, where `<port>` is the lowest TCP port that the process whose
  command line matches the `process` regular expression listens on, then the next one each time the answer is
  not the board's JSON. `path` defaults to `/state.json`.

```toml
[board]
process = '(^|[\s/])board\.py(\s|$)'
path = "/state.json"
checkout_root = "~/code"
stages = ["Plan", "Code", "Review", "Test"]
```

The JSON:

```json
{"agents": [{"sid": "<Claude session id>", "stage": 1, "where": "repo-1"}]}
```

- `stage`: index into `stages`; a number outside the list, such as `-1`, shows no label.
- `where`: a folder relative to `checkout_root`. When it holds a `.git` folder, the panel uses it as the session's
  repository, ahead of the status-line file.
- Entries without `sid` are ignored.
