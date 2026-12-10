# The panel

The panel lists the Claude Code sessions whose terminal is a tab of the front iTerm2 window (or of the last one
that was in front), newest first, and refreshes every 2 seconds. Click a card to bring its tab to the front.

## A card

- **Status dot**: pulsing while Claude works, a ring when idle, red (with a red border) when the session waits
  for you.
- **Title**: the iTerm2 session name when it says more than the profile or the folder, then the first prompt.
- **Details**: folder, model, the tool Claude is running right now (or "thinking"), time since the last activity.
- **Stage**: a label from the optional [board](integrations.md#board).
- **Branch**: the checked-out branch, or on a detached HEAD the remote branch at HEAD.
- **Pull request**: number and state (open, draft, merged, closed) from `gh pr view`, looked up in the background
  at most every 2 minutes. None on `main` or `master`, and none without `gh`.
- **Ports**: TCP ports that processes started by the session listen on, such as dev servers. Claude's own ports
  are left out.
- **Workers**: running subagents and `codex exec` runs started by the session, each with its task and current
  step. A worker turns red after 5 minutes without activity; a subagent whose log has not changed for 2 hours is
  no longer listed.

The folder, branch and pull request are those of the folder the session started in, unless a
[status-line file](integrations.md#repository-of-a-session) or the board names another repository.

## Notifications

The panel posts a macOS notification, through iTerm2, in two cases:

- A Claude session starts waiting for you, for example for a permission. It reads "<card name> — waiting for
  you". A session that is already waiting when the panel starts does not notify.
- A hook writes a new alert for a session ([how](integrations.md#notifications)). The notification has the
  card's name and the alert's text, cut to about 180 characters and without control characters.

When a hook's alert and the change to waiting come within about 10 seconds of each other, as with a Claude Code
`Notification` hook, you get one notification, the alert's, and the "waiting for you" one comes up to 5 seconds
later when there is no alert.

Each notifies once, for sessions in any iTerm2 window, also when the panel is not open. Not for the tab you are
looking at. Clicking the notification brings that tab back. Set `notifications = false` in the
[config](configuration.md#notifications) to turn them off. If none appears, see the [FAQ](../FAQ.md).

The cards of the front window also show a 💬 button, with a count when there is more than one, for the alerts that
your hooks wrote for that session. Click it to open them; **Mark read** hides them in the panel only. They go
away by themselves when you type a prompt or a `!` command in that session, and do not appear while you are
looking at that tab.

## Messages

| Message | Meaning |
|---|---|
| No Claude sessions in this window | No session listed by `claude agents --json` runs in a tab of this window |
| Panel error: … | The config file or the code failed; see the [FAQ](../FAQ.md) |
| Panel not reachable | The page cannot reach the script's server |

The panel shows these in the [language](configuration.md#languages) you chose.
