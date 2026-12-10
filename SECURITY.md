# Security policy

## Reporting a vulnerability

Please report security problems privately through GitHub: open the repository's **Security** tab and choose
**Report a vulnerability**. Do not open a public issue.

This is a one-person project maintained in spare time, so replies and fixes are best effort, with no fixed
timeline.

## Supported versions

Only the latest commit on `main` gets fixes.

## Scope

In scope: the panel's local web server (what it serves and to whom, the secret token in its address, the Host and
Origin checks on its requests), the way it reads Claude Code and Codex transcripts, the commands it runs, and its
updates (the request to GitHub, `brew upgrade` of the cask, whose tap pins each release's checksum, `git pull` in
a clone, and the restart).

Out of scope: attacks that already need code running as your macOS user, since such code can read the same files
the panel reads and the token in iTerm2's preferences.
