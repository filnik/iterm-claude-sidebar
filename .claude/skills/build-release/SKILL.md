---
name: build-release
description: Releases a new version of the iTerm2 Claude panel and checks it as users get it. It raises the version, moves the Unreleased changelog notes under it, has the maintainer commit, tag and push, updates the Homebrew cask in filnik/homebrew-tap with the tag's tarball checksum and checks it, waits for the tap's CI, then publishes the GitHub release and checks what the panel's updater sees. The maintainer only runs the two /approve steps (release commit and tag, tap commit). Use for "/build-release", "/build-release 0.4.0", "facciamo la release", "pubblica la nuova versione", "release 0.3.3". Not for a commit without a release (commit-push) or for the README.
---

# build-release

The maintainer's release, start to end, with two stops where the maintainer runs `/approve`. The steps and their
reasons are in `docs/development.md` (Releasing); this skill runs them and checks each one.

```
preflight → version → changelog → stop 1: commit + tag + push (maintainer) → tarball checksum → cask
→ stop 2: tap commit + push (maintainer) → tap CI → gh release create → check what users get → report
```

## Rules

- **The cask before the release.** Every panel finds a new version through GitHub's `releases/latest` and, in
  `"auto"` mode with Homebrew, runs `brew update` and `brew upgrade --cask iterm-claude-sidebar`. A release
  published while the tap still has the old version makes those panels record a failed upgrade, retried only 6
  hours later. So: tag first (the cask downloads the tag's tarball), then the cask and its CI, then the release.
  This works because the cask's livecheck reads the repository's tags (`strategy :git`): `brew audit --online`, in
  step 5 and in the tap's CI, refuses a version that livecheck does not find, and `:github_latest` would not find it
  before the release. Keep `strategy :git`.
- **Commits, tags and pushes are the maintainer's.** A hook (`block-git-write.sh`) blocks them for Claude. Write
  the exact command to this session's `<scratchpad>/approve.sh` with the Write tool (a Bash heredoc holding a commit
  trips the guard), show it, and ask for `/approve`. If `/approve` says it cannot push, give `! approve`. One
  proposal at a time: a new `approve.sh` replaces the last.
- **gh and the tap's git outside the sandbox.** gh needs the keychain (in the sandbox it fails with
  `x509: OSStatus -26276` or an invalid keyring token); the tap checkout's `.git` is outside the writable folders.
- **gh acts as the repository's owner, filnik.** `gh auth status` names the active account. When it is another
  one, prefix every gh command with `GH_CONFIG_DIR=~/.config/gh-personal`.
- **Never `--draft` or `--prerelease`:** the panel asks `releases/latest`, which skips both.
- **A published tag never moves.** The cask's `sha256` is that of the tag's tarball: moving or recreating the tag
  breaks every install. A bad release is fixed by a new version. The notes text can still be edited.
- **Never install, upgrade or uninstall the cask on this Mac.** The maintainer's panel runs from this clone; the
  checks use a temporary tap that is removed afterwards.

## 1. Preflight

Stop and say why at the first failure:

- `git status --porcelain` is empty, the branch is `main`, and after `git fetch`, HEAD is `origin/main`;
- the last tag, `git describe --tags --abbrev=0`, is published (`gh release view <tag>`);
- `git log --oneline <last tag>..HEAD` lists the changes, and `CHANGELOG.md` has entries under `## [Unreleased]`.
  If no change since the tag touches what users get (`claude_sidebar.py`, `claude_panel.py`, the config), ask
  whether to release anyway; if the changes have no changelog entry, write it in step 3;
- `python3 -m unittest test_claude_sidebar` passes;
- the tap checkout, `~/Documents/projects/homebrew-tap`, has a clean `git status --porcelain` and, after
  `git pull --ff-only` (outside the sandbox), is `origin/main`;
- no Homebrew tap named `filnik` exists: `ls "$(brew --repository)/Library/Taps/filnik"` finds nothing. If it does,
  stop and ask: step 5 creates and deletes that folder.

## 2. Version

- `VERSION`: the argument. Without one, from the Unreleased headings: `### Added`, `### Changed` or
  `### Removed` raise the minor number (0.3.2 → 0.4.0), only `### Fixed` or `### Security` the last one
  (0.3.2 → 0.3.3).
- No tag `v<VERSION>` may exist, here or on GitHub (`git ls-remote --tags origin v<VERSION>`).
- Change only the `VERSION = "…"` line of `claude_sidebar.py`.

## 3. Changelog

In `CHANGELOG.md`:

- rename `## [Unreleased]` to `## [<VERSION>] - <YYYY-MM-DD>` (today) and put a new empty `## [Unreleased]` above it;
- at the bottom, point `[Unreleased]:` to `compare/v<VERSION>...HEAD` and add
  `[<VERSION>]: https://github.com/filnik/iterm-claude-sidebar/releases/tag/v<VERSION>` above the previous version's
  line.

Read the section as release notes: what users notice, in the panel's own words, most important first. Leave out
tests, docs and refactors unless users see them. Then run the tests again: one checks that `VERSION` and the
changelog match.

## 4. Stop 1: commit, tag and push (maintainer)

Show the version's changelog section. Write this command, with the attribution lines the session asks for, to
`<scratchpad>/approve.sh` with the Write tool, show it, and ask for `/approve`:

```
cd <repo> && git add CHANGELOG.md claude_sidebar.py && git commit -m "Release <VERSION>" -m "<attribution>" && git tag -a v<VERSION> -m v<VERSION> && git push origin main v<VERSION>
```

Wait for the maintainer. Then check:

- `git status --porcelain` is empty and HEAD is `origin/main`;
- `git diff --stat HEAD~1 HEAD` shows only `CHANGELOG.md` and `claude_sidebar.py`;
- `git ls-remote --tags origin 'v<VERSION>^{}'` gives HEAD's full sha.

## 5. Cask

Outside the sandbox, in `$TMPDIR`, deleting the downloads afterwards:

- download `https://github.com/filnik/iterm-claude-sidebar/archive/refs/tags/v<VERSION>.tar.gz` twice and compare
  their `shasum -a 256`: they must match;
- the tarball holds `iterm-claude-sidebar-<VERSION>/claude_panel.py` (the cask's postflight links that path) and a
  `claude_sidebar.py` whose `VERSION` is `<VERSION>`.

In `~/Documents/projects/homebrew-tap/Casks/iterm-claude-sidebar.rb` change only `version` to `VERSION` and
`sha256` to that checksum. Then check it through a temporary tap that is removed afterwards:

```
T="$(brew --repository)/Library/Taps/filnik/homebrew-tap"   # must not exist (step 1)
mkdir -p "$T/Casks" && cp Casks/iterm-claude-sidebar.rb "$T/Casks/"
export HOMEBREW_NO_REQUIRE_TAP_TRUST=1 HOMEBREW_NO_AUTO_UPDATE=1
brew style --cask filnik/tap/iterm-claude-sidebar
brew audit --cask --strict --online filnik/tap/iterm-claude-sidebar
brew livecheck --cask filnik/tap/iterm-claude-sidebar          # <VERSION> ==> <VERSION>
rm -rf "$(brew --repository)/Library/Taps/filnik"; rm -f ~/Library/Caches/Homebrew/downloads/*--iterm-claude-sidebar-<VERSION>.tar.gz
```

All three must pass. If the audit says the version differs from the one retrieved by livecheck, the cask's
livecheck no longer reads tags: see the rule above.

## 6. Stop 2: tap commit and push (maintainer)

Write this command, with the attribution lines, to `<scratchpad>/approve.sh` with the Write tool, show it, and ask
for `/approve`:

```
cd ~/Documents/projects/homebrew-tap && git add Casks/iterm-claude-sidebar.rb && git commit -m "iterm-claude-sidebar <VERSION>" -m "<attribution>" && git push
```

Then check that the tap's HEAD is its `origin/main` and that the commit changes only the cask.

## 7. Tap CI, then publish

Find the tap's CI run for that commit (`gh run list -R filnik/homebrew-tap --commit <sha>`) and wait for it with
`gh run watch <id> -R filnik/homebrew-tap --exit-status`, run in the background. It runs style, audit and
livecheck, and installs and uninstalls the cask. If it fails, stop: report its failed step
(`gh run view <id> -R filnik/homebrew-tap --log-failed | tail -40`) and do not publish.

When it passes, from the repo, outside the sandbox:

```
gh release create v<VERSION> --verify-tag --title v<VERSION> \
  --notes "$(awk '/^## \[<VERSION with dots escaped>\]/{f=1;next} /^(## |\[)/{f=0} f' CHANGELOG.md)"
```

## 8. Check what users get

Outside the sandbox:

- `curl -sSL https://api.github.com/repos/filnik/iterm-claude-sidebar/releases/latest` (what every panel asks) has
  `tag_name` `v<VERSION>`;
- `gh release view v<VERSION> --json isDraft,isPrerelease,body` shows a release that is neither a draft nor a
  pre-release, and its body is the changelog section;
- `https://github.com/filnik/iterm-claude-sidebar/releases/latest` redirects to `v<VERSION>`.

## 9. Report

In the maintainer's language:

- the release link, the version and the tarball's SHA-256;
- the checks of steps 5, 7 and 8;
- how users get it: in `"auto"` mode the panel installs it by itself within 6 hours; with `"notify"`, or in a
  clone, the panel shows **Update now**; by hand, `brew upgrade --cask iterm-claude-sidebar`;
- the maintainer's own panel runs from this clone: changes to `main()` and its background loops apply only after a
  restart (**Update now**, or **Scripts › AutoLaunch › claude_panel.py**), since live reload leaves them out.
