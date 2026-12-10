#!/usr/bin/env python3
"""iTerm2 toolbelt panel: the Claude Code sessions of the front window, with their running subagents and Codex runs,
branch, PR and listening ports."""

import asyncio
import glob
import hmac
import importlib
import json
import math
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import time
import tomllib
import traceback
from datetime import datetime
from urllib.parse import unquote

TAIL_BYTES = 262144
SUBAGENT_MAX_AGE = 2 * 3600
GIT = "/usr/bin/git"
PR_TTL = 120
BOARD_TTL = 4
RUN_TIMEOUT = 10
PRUNE_EVERY = 600
MAX_HEADERS = 100
DEFAULT_PORT = 47321
# iTerm scripts do not get the login shell's PATH
SEARCH_DIRS = ("~/.local/bin", "/opt/homebrew/bin", "/usr/local/bin")
ACTIVATE_HEADER = "x-claude-sidebar"
NOTIFY_POLL = 5
NOTIFY_MAX = 180
NOTIFY_MERGE = 10
NOTIFY_NAME = 60
# seconds a session missing from the listing keeps its last status, so that one failed listing forgets nothing
NOTIFY_FORGET = 60
# C0 and C1 controls and DEL: nothing that would act as an escape sequence in the terminal
CONTROLS = re.compile("[\x00-\x1f\x7f-\x9f]")
# "" asks in the panel; see Updates below
UPDATE_MODES = ("", "auto", "notify", "off")
TOOL_ID = "io.github.filnik.claude-sidebar"
DEFAULTS = "/usr/bin/defaults"
ITERM_DOMAIN = "com.googlecode.iterm2"
SETTING_TIMEOUT = 3
# seconds the first start waits for a window, which the Toolbelt's menu items need
WINDOW_WAIT = 120
WINDOW_POLL = 1

STRINGS = {
    "en": {
        "thinking": "thinking", "command": "command: {cmd}", "finished": "done",
        "now": "now", "minutes": "{n}m", "hours": "{n}h", "days": "{n}d",
        "error_at": "{error} ({where}, line {line})", "default_account": "default",
        "loading": "Loading…", "agent": "Agent", "close": "Close", "mark_read": "Mark read",
        "no_sessions": "No Claude sessions in this window", "panel_error": "Panel error: {error}",
        "unreachable": "Panel not reachable. Start it from Scripts › AutoLaunch › claude_panel.py.",
        "pr_open": "open", "pr_merged": "merged", "pr_closed": "closed", "pr_draft": "draft",
        "update_ask": "Update this panel by itself? It asks GitHub for new versions every 6 hours.",
        "update_yes": "Update by itself", "update_no": "Never",
        "update_available": "Version {version} is available.", "update_command": "To install it:",
        "update_now": "Update now", "update_retry": "Try again",
        "update_installing": "Updating to {version}: the panel restarts by itself.",
        "update_failed": "Could not update to {version}. Details: {log}",
        "update_done": "Updated to {version}.",
        "update_config": "In the config, updates must be \"auto\", \"notify\" or \"off\": updates stay off until it is fixed.",
        "notify_waiting": "waiting for you",
        "notifications_config": "In the config, notifications must be true or false: notifications stay off until it is fixed.",
    },
    "it": {
        "thinking": "ragiona", "command": "comando: {cmd}", "finished": "finito",
        "now": "ora", "minutes": "{n}m", "hours": "{n}h", "days": "{n}g",
        "error_at": "{error} ({where}, riga {line})", "default_account": "predefinito",
        "loading": "Carico…", "agent": "Agente", "close": "Chiudi", "mark_read": "Letta",
        "no_sessions": "Nessuna sessione Claude in questa finestra", "panel_error": "Errore del pannello: {error}",
        "unreachable": "Pannello non raggiungibile. Avvialo da Scripts › AutoLaunch › claude_panel.py.",
        "pr_open": "aperta", "pr_merged": "mergiata", "pr_closed": "chiusa", "pr_draft": "bozza",
        "update_ask": "Aggiornare il pannello da solo? Chiede a GitHub le nuove versioni ogni 6 ore.",
        "update_yes": "Aggiorna da solo", "update_no": "Mai",
        "update_available": "È disponibile la versione {version}.", "update_command": "Per installarla:",
        "update_now": "Aggiorna ora", "update_retry": "Riprova",
        "update_installing": "Aggiornamento alla {version}: il pannello si riavvia da solo.",
        "update_failed": "Aggiornamento alla {version} non riuscito. Dettagli: {log}",
        "update_done": "Aggiornato alla {version}.",
        "update_config": "Nel config, updates deve essere \"auto\", \"notify\" o \"off\": gli aggiornamenti restano spenti finché non si corregge.",
        "notify_waiting": "ti aspetta",
        "notifications_config": "Nel config, notifications deve essere true o false: le notifiche restano spente finché non si corregge.",
    },
    "fr": {
        "thinking": "réfléchit", "command": "commande : {cmd}", "finished": "terminé",
        "now": "à l'instant", "minutes": "{n} min", "hours": "{n} h", "days": "{n} j",
        "error_at": "{error} ({where}, ligne {line})", "default_account": "par défaut",
        "loading": "Chargement…", "agent": "Agent", "close": "Fermer", "mark_read": "Lu",
        "no_sessions": "Aucune session Claude dans cette fenêtre", "panel_error": "Erreur du panneau : {error}",
        "unreachable": "Panneau injoignable. Lancez-le depuis Scripts › AutoLaunch › claude_panel.py.",
        "pr_open": "ouverte", "pr_merged": "fusionnée", "pr_closed": "fermée", "pr_draft": "brouillon",
        "update_ask": "Mettre à jour le panneau tout seul ? Il demande à GitHub les nouvelles versions toutes les 6 heures.",
        "update_yes": "Mettre à jour tout seul", "update_no": "Jamais",
        "update_available": "La version {version} est disponible.", "update_command": "Pour l'installer :",
        "update_now": "Mettre à jour", "update_retry": "Réessayer",
        "update_installing": "Mise à jour vers {version} : le panneau redémarre tout seul.",
        "update_failed": "Échec de la mise à jour vers {version}. Détails : {log}",
        "update_done": "Mis à jour vers {version}.",
        "update_config": "Dans la config, updates doit valoir \"auto\", \"notify\" ou \"off\" : les mises à jour restent coupées d'ici là.",
        "notify_waiting": "vous attend",
        "notifications_config": "Dans la config, notifications doit valoir true ou false : les notifications restent coupées d'ici là.",
    },
    "de": {
        "thinking": "denkt nach", "command": "Befehl: {cmd}", "finished": "fertig",
        "now": "jetzt", "minutes": "{n} Min.", "hours": "{n} Std.", "days": "{n} Tg.",
        "error_at": "{error} ({where}, Zeile {line})", "default_account": "Standard",
        "loading": "Wird geladen…", "agent": "Agent", "close": "Schließen", "mark_read": "Gelesen",
        "no_sessions": "Keine Claude-Sitzungen in diesem Fenster", "panel_error": "Fehler im Panel: {error}",
        "unreachable": "Panel nicht erreichbar. Starte es über Scripts › AutoLaunch › claude_panel.py.",
        "pr_open": "offen", "pr_merged": "gemergt", "pr_closed": "geschlossen", "pr_draft": "Entwurf",
        "update_ask": "Das Panel selbst aktualisieren? Es fragt GitHub alle 6 Stunden nach neuen Versionen.",
        "update_yes": "Selbst aktualisieren", "update_no": "Nie",
        "update_available": "Version {version} ist verfügbar.", "update_command": "Zum Installieren:",
        "update_now": "Jetzt aktualisieren", "update_retry": "Erneut versuchen",
        "update_installing": "Aktualisierung auf {version}: Das Panel startet sich selbst neu.",
        "update_failed": "Aktualisierung auf {version} fehlgeschlagen. Details: {log}",
        "update_done": "Auf {version} aktualisiert.",
        "update_config": "In der Config muss updates \"auto\", \"notify\" oder \"off\" sein: Bis dahin bleiben Updates aus.",
        "notify_waiting": "wartet auf dich",
        "notifications_config": "In der Config muss notifications true oder false sein: Bis dahin bleiben Benachrichtigungen aus.",
    },
}

CONFIG_PATH = os.path.expanduser(os.environ.get("CLAUDE_SIDEBAR_CONFIG") or "~/.config/claude-sidebar/config.toml")


def find_binary(configured, name):
    """The configured path, else `name` on PATH or in SEARCH_DIRS, else None."""
    if configured:
        return os.path.expanduser(configured)
    dirs = os.environ.get("PATH", "").split(os.pathsep) + [os.path.expanduser(d) for d in SEARCH_DIRS]
    return shutil.which(name, path=os.pathsep.join(dirs))


def board_settings(board):
    """The [board] table, or None when it says neither where the board's JSON is nor how to find its process."""
    if not board or not (board.get("url") or board.get("process")):
        return None
    return {
        "url": str(board.get("url", "")),
        "process": re.compile(board["process"]) if board.get("process") else None,
        "path": str(board.get("path", "/state.json")),
        "checkout_root": os.path.expanduser(str(board.get("checkout_root", ""))),
        "stages": [str(s) for s in board.get("stages", [])],
    }


def settings(raw):
    language = raw.get("language", "en")
    language = language if isinstance(language, str) and language in STRINGS else "en"
    updates = raw.get("updates", "")
    notifications = raw.get("notifications", True)
    accounts = [(str(a.get("label") or os.path.basename(str(a["config_dir"]).rstrip("/"))),
                 os.path.expanduser(str(a["config_dir"]))) for a in raw.get("accounts", [])]
    return {
        "language": language,
        "port": int(raw.get("port", DEFAULT_PORT)),
        "accounts": accounts or [(STRINGS[language]["default_account"], os.path.expanduser("~/.claude"))],
        "claude": find_binary(raw.get("claude"), "claude") or "claude",
        "gh": find_binary(raw.get("gh"), "gh"),
        "alerts_dir": os.path.expanduser(str(raw.get("alerts_dir", "~/.cache/claude-sidebar/alerts"))),
        "statusline_dir": os.path.expanduser(str(raw.get("statusline_dir", "~/.cache/claude-sidebar/statusline"))),
        "board": board_settings(raw.get("board")),
        # a wrong value turns updates off and says so in the panel, without hiding the sessions
        "updates": updates if updates in UPDATE_MODES else "off",
        "updates_invalid": updates not in UPDATE_MODES,
        # same for notifications: a value that is not true or false turns them off and says so
        "notifications": notifications is True,
        "notifications_invalid": not isinstance(notifications, bool),
        "error": "",
    }


def load_config(path):
    """The TOML settings at path with defaults for what is missing; a file that cannot be used gives the defaults
    and an error to show in the panel."""
    try:
        with open(path, "rb") as f:
            return settings(tomllib.load(f))
    except FileNotFoundError:
        return settings({})
    except (OSError, ValueError, TypeError, KeyError, AttributeError, re.error) as e:
        return dict(settings({}), error=f"{path}: {e}")


CONFIG = load_config(CONFIG_PATH)
T = STRINGS[CONFIG["language"]]


def parse(lines):
    for line in lines:
        try:
            yield json.loads(line)
        except ValueError:
            pass


def text_blocks(content):
    if isinstance(content, str):
        return [content]
    return [b.get("text", "") for b in content or [] if isinstance(b, dict) and b.get("type") in ("text", "input_text")]


def first_prompt(lines):
    for entry in parse(lines):
        if entry.get("type") != "user" or entry.get("isMeta"):
            continue
        for text in text_blocks(entry.get("message", {}).get("content")):
            text = text.strip()
            if text and not text.startswith("<"):
                return " ".join(text.split())
    return ""


def last_model(entries):
    for entry in reversed(entries):
        model = entry.get("message", {}).get("model") if entry.get("type") == "assistant" else None
        if model and not model.startswith("<"):
            return model
    return ""


def describe_tool(name, args):
    args = args if isinstance(args, dict) else {}
    name = name.split("__")[-1] if name.startswith("mcp__") else name
    if name == "Bash":
        detail = args.get("description") or args.get("command", "")
    elif name in ("Read", "Edit", "Write", "NotebookEdit"):
        detail = os.path.basename(args.get("file_path") or args.get("notebook_path") or "")
    else:
        detail = next((args[k] for k in ("description", "skill", "pattern", "query", "url") if args.get(k)), "")
    detail = " ".join(str(detail).split())
    return f"{name}: {detail}" if detail else name


def claude_step(entries):
    """What a Claude transcript is doing right now: the pending tool, or thinking."""
    for entry in reversed(entries):
        kind = entry.get("type")
        content = entry.get("message", {}).get("content")
        if kind == "assistant" and isinstance(content, list):
            uses = [b for b in content if isinstance(b, dict) and b.get("type") == "tool_use"]
            return describe_tool(uses[-1].get("name", ""), uses[-1].get("input")) if uses else ""
        if kind == "user":
            return T["thinking"]
    return ""


def codex_task(entries):
    for entry in entries:
        payload = entry.get("payload", {})
        if payload.get("type") != "message" or payload.get("role") != "user":
            continue
        for text in text_blocks(payload.get("content")):
            text = text.strip()
            if text and not text.startswith(("# AGENTS.md", "<")):
                line = next(l for l in text.splitlines() if l.strip())
                return line.strip().lstrip("#").strip()
    return ""


STRING = r'"(?:[^"\\]|\\.)*"'
CMD = re.compile(rf'"?(?:cmd|command)"?\s*:\s*(\[\s*{STRING}(?:\s*,\s*{STRING})*\s*\]|{STRING})')


def command_of(raw):
    """The command in a Codex tool call's input: the string, or the last element of an argv array; None if none."""
    match = CMD.search(raw)
    if not match:
        return None
    text = re.findall(STRING, match.group(1))[-1]
    try:
        text = json.loads(text)
    except ValueError:
        text = text[1:-1]
    return " ".join(text.split())


def codex_step(entries):
    pending = {}
    last = last_cmd = ""
    finished = False
    for entry in entries:
        payload = entry.get("payload", {})
        kind = payload.get("type")
        if kind in ("custom_tool_call", "function_call"):
            raw = str(payload.get("input") or payload.get("arguments") or "")
            cmd = command_of(raw)
            if cmd is not None:
                last_cmd = cmd
            waits = "write_stdin" in raw and last_cmd
            pending[payload.get("call_id")] = T["command"].format(cmd=last_cmd) if cmd is not None or waits else payload.get("name", "")
        elif kind in ("custom_tool_call_output", "function_call_output"):
            pending.pop(payload.get("call_id"), None)
        elif kind == "task_complete":
            finished = True
        elif kind == "task_started":
            finished = False
            pending.clear()
        if kind:
            last = kind
    if finished:
        return T["finished"]
    if pending:
        return list(pending.values())[-1]
    return T["thinking"] if last else ""


def prompted_at(entries):
    """Epoch of the user's last prompt or `!` line in the transcript tail, 0 if there is none."""
    for entry in reversed(entries):
        if entry.get("type") != "user" or entry.get("isMeta"):
            continue
        texts = text_blocks(entry.get("message", {}).get("content"))
        human = (entry.get("origin") or {}).get("kind") == "human"
        if human or any(t.startswith("<bash-input>") for t in texts):
            try:
                return datetime.fromisoformat(entry["timestamp"].replace("Z", "+00:00")).timestamp()
            except (KeyError, ValueError):
                return 0
    return 0


# kept across live reloads, so a prompt that left the transcript tail is not forgotten after an edit
_prompts = globals().setdefault("_prompts", {})


def last_prompt(session_id, entries):
    """prompted_at, remembered per session so it never moves back when the prompt leaves the tail."""
    _prompts[session_id] = max(_prompts.get(session_id, 0), prompted_at(entries))
    return _prompts[session_id]


def is_time(value):
    return isinstance(value, int) or isinstance(value, float) and math.isfinite(value)


def alerts_path(iterm_id):
    return os.path.join(CONFIG["alerts_dir"], iterm_id + ".jsonl")


def pending_alerts(iterm_id, since, remove=True):
    """The alerts a hook wrote for this iTerm session after `since`; with `remove`, the file goes once none is left,
    unless a hook appended to it after it was read."""
    path = alerts_path(iterm_id)
    try:
        with open(path, "rb") as f:
            data = f.read()
            inode = os.fstat(f.fileno()).st_ino
    except OSError:
        return []
    alerts = [a for a in parse(data.decode("utf-8", "replace").splitlines())
              if isinstance(a, dict) and is_time(a.get("at")) and a["at"] > since]
    if not alerts and remove:
        try:
            stat = os.stat(path)
            if (stat.st_ino, stat.st_size) == (inode, len(data)):
                os.remove(path)
        except OSError:
            pass
    return alerts


def format_ago(seconds):
    if seconds < 60:
        return T["now"]
    if seconds < 3600:
        return T["minutes"].format(n=int(seconds // 60))
    if seconds < 86400:
        return T["hours"].format(n=int(seconds // 3600))
    return T["days"].format(n=int(seconds // 86400))


_cache = {}
# cache keys used since the last prune
_touched, _pruned = set(), {"at": 0}


def prune_caches(now):
    """Every PRUNE_EVERY seconds, drops the cache entries that no snapshot used since the last time."""
    if now - _pruned["at"] < PRUNE_EVERY:
        return
    for cache in (_cache, _heads, _transcripts, _rollouts, _prs, _prompts):
        for key in [k for k in cache if k not in _touched]:
            del cache[key]
    _touched.clear()
    _pruned["at"] = now


def read_tail(path):
    """(entries of the last TAIL_BYTES, mtime), cached until the file changes."""
    _touched.add(path)
    stat = os.stat(path)
    key = (stat.st_mtime, stat.st_size)
    cached = _cache.get(path)
    if cached and cached[0] == key:
        return cached[1], stat.st_mtime
    with open(path, "rb") as f:
        f.seek(max(0, stat.st_size - TAIL_BYTES))
        lines = f.read().decode("utf-8", "replace").splitlines()
    entries = list(parse(lines[1:] if stat.st_size > TAIL_BYTES else lines))
    _cache[path] = (key, entries)
    return entries, stat.st_mtime


_heads = {}


def read_head(path, reader):
    """reader's result on the first 400 lines, cached once it is not empty or all 400 lines are written."""
    _touched.add(path)
    if path not in _heads:
        with open(path, "rb") as f:
            lines = [f.readline().decode("utf-8", "replace") for _ in range(400)]
        head = reader(lines)
        if not head and not lines[-1].endswith("\n"):
            return head
        _heads[path] = head
    return _heads[path]


_transcripts = {}


def transcript_path(config_dir, session_id):
    path = _transcripts.get(session_id)
    if not path or not os.path.exists(path):
        found = glob.glob(os.path.join(config_dir, "projects", "*", session_id + ".jsonl"))
        path = _transcripts[session_id] = found[0] if found else None
    return path


def subagents(transcript, now):
    result = []
    for meta_path in glob.glob(os.path.join(transcript[:-len(".jsonl")], "subagents", "*.meta.json")):
        log_path = meta_path[:-len(".meta.json")] + ".jsonl"
        try:
            if now - os.path.getmtime(log_path) > SUBAGENT_MAX_AGE:
                continue
            with open(meta_path) as f:
                meta = json.load(f)
            if not isinstance(meta, dict) or meta.get("finished"):
                continue
            entries, mtime = read_tail(log_path)
        except (OSError, ValueError):
            continue
        result.append({"kind": "agent", "title": meta.get("description", ""), "step": claude_step(entries),
                       "idle": now - mtime})
    return result


def codex_runs(roots, rollout_of, now):
    result = []
    for root, started in roots:
        path = rollout_of.get(root)
        if path and os.path.exists(path):
            entries, mtime = read_tail(path)
            result.append({"kind": "codex", "title": read_head(path, lambda l: codex_task(parse(l))),
                           "step": codex_step(entries), "idle": now - mtime})
        else:
            result.append({"kind": "codex", "title": "", "step": "", "idle": now - started})
    return result


async def run(*args, env=None, cwd=None, timeout=RUN_TIMEOUT):
    """The command's stdout, or "" when it takes longer than timeout seconds (it is killed)."""
    proc = await asyncio.create_subprocess_exec(
        *args, env=env, cwd=cwd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout)
    except TimeoutError:
        try:
            proc.kill()
        except ProcessLookupError:
            pass
        return ""
    return out.decode("utf-8", "replace")


async def list_sessions(config_dir):
    env = dict(os.environ, CLAUDE_CONFIG_DIR=config_dir)
    try:
        return json.loads(await run(CONFIG["claude"], "agents", "--json", env=env) or "[]")
    except ValueError:
        return []


async def processes():
    """pid -> (ppid, tty, start epoch, command)."""
    table = {}
    for line in (await run("/bin/ps", "-A", "-o", "pid=,ppid=,tty=,lstart=,command=", env=dict(os.environ, LC_ALL="C"))).splitlines():
        parts = line.split(None, 8)
        if len(parts) < 9:
            continue
        try:
            started = time.mktime(time.strptime(" ".join(parts[3:8]), "%a %b %d %H:%M:%S %Y"))
        except ValueError:
            started = time.time()
        table[int(parts[0])] = (int(parts[1]), parts[2], started, parts[8])
    return table


def is_codex(command):
    return re.search(r"(^|/)codex(\s|$)", command.split(" exec", 1)[0]) is not None and " exec" in command


def children_of(table):
    children = {}
    for child, (parent, *_rest) in table.items():
        children.setdefault(parent, []).append(child)
    return children


def codex_roots(table, pid):
    """Topmost `codex exec` processes below pid, with their start time."""
    children = children_of(table)
    roots, stack = [], list(children.get(pid, []))
    while stack:
        current = stack.pop()
        if is_codex(table[current][3]):
            roots.append((current, table[current][2]))
        else:
            stack.extend(children.get(current, []))
    return roots


_rollouts = {}


async def find_rollouts(table, roots):
    """root codex pid -> rollout path, read with lsof from the codex process tree until one is open; the oldest
    rollout (the run's own, not a sub-agent's) wins."""
    for root in [r for r in _rollouts if r not in table]:
        del _rollouts[root]
    _touched.update(root for root, _ in roots)
    missing = [root for root, _ in roots if root not in _rollouts]
    if missing:
        family = {}
        for root in missing:
            stack = [root]
            while stack:
                current = stack.pop()
                family[current] = root
                stack.extend(p for p, info in table.items() if info[0] == current)
        out = await run("/usr/sbin/lsof", "-a", "-n", "-P", "-p", ",".join(map(str, family)), "-Fn")
        current = None
        for line in out.splitlines():
            if line.startswith("p"):
                current = family.get(int(line[1:]))
            elif current is not None and line.startswith("n") and "/.codex/sessions/" in line and line.endswith(".jsonl"):
                old = _rollouts.get(current)
                if not old or os.path.basename(line[1:]) < os.path.basename(old):
                    _rollouts[current] = line[1:]
    return _rollouts


def port_owners(table, pids):
    """Process below each Claude pid -> that Claude pid. Claude's own internal ports are left out."""
    children, owner = children_of(table), {}
    for pid in pids:
        stack = list(children.get(pid, []))
        while stack:
            current = stack.pop()
            owner[current] = pid
            stack.extend(children.get(current, []))
    return owner


def listening_ports(lsof_output, owner):
    """`lsof -Fpn` output -> Claude pid -> sorted listening ports."""
    result, current = {}, None
    for line in lsof_output.splitlines():
        if line.startswith("p"):
            current = owner.get(int(line[1:]))
        elif line.startswith("n") and current is not None:
            result.setdefault(current, set()).add(int(line.rsplit(":", 1)[1]))
    return {pid: sorted(ports) for pid, ports in result.items()}


async def ports_by_session(table, pids):
    owner = port_owners(table, pids)
    if not owner:
        return {}
    out = await run("/usr/sbin/lsof", "-a", "-nP", "-iTCP", "-sTCP:LISTEN", "-p", ",".join(map(str, owner)), "-Fpn")
    return listening_ports(out, owner)


def work_dir(session):
    """The repo the session works on, as a status-line script wrote it (sessions often start in a parent folder
    and work on a checkout with absolute paths); the launch folder until that file exists."""
    try:
        with open(os.path.join(CONFIG["statusline_dir"], "repo-" + session["sessionId"])) as f:
            return f.read().strip() or session["cwd"]
    except OSError:
        return session["cwd"]


async def branch_of(cwd):
    """The checked-out branch, or on a detached HEAD (a colleague's PR checked out as origin/x) the remote branch at HEAD."""
    branch = (await run(GIT, "-C", cwd, "branch", "--show-current")).strip()
    if branch:
        return branch
    remote = await run(GIT, "-C", cwd, "branch", "-r", "--points-at", "HEAD", "--format=%(refname:lstrip=3)")
    return next((b for b in remote.split() if b != "HEAD"), "")


PR_STATES = {"OPEN": "open", "MERGED": "merged", "CLOSED": "closed"}
_prs, _pr_tasks = {}, {}


def pr_label(data):
    if not data or "number" not in data:
        return None
    state = "draft" if data.get("isDraft") and data.get("state") == "OPEN" else PR_STATES.get(data.get("state"), "")
    return {"number": data["number"], "state": state}


async def load_pr(key):
    cwd, branch = key
    try:
        data = pr_label(json.loads(await run(CONFIG["gh"], "pr", "view", "--json", "number,state,isDraft", "--", branch, cwd=cwd) or "null"))
    except Exception:
        data = None
    finally:
        _pr_tasks.pop(key, None)
    _prs[key] = (time.time(), data)


def cached_pr(cwd, branch, now):
    """The branch's PR from a gh lookup run in the background at most every PR_TTL seconds; None without gh."""
    if not CONFIG["gh"] or not branch or branch in ("main", "master"):
        return None
    key = (cwd, branch)
    _touched.add(key)
    at, pr = _prs.get(key, (0, None))
    if now - at > PR_TTL and key not in _pr_tasks:
        _pr_tasks[key] = asyncio.ensure_future(load_pr(key))
    return pr


_board = {"at": 0, "pid": None, "port": None, "failed": 0, "sessions": {}}


def is_board(command, pattern):
    return pattern.search(command) is not None


def board_sessions(state, board):
    """The board's JSON -> session id -> (stage label, checkout folder), each empty when the board has none.
    The board's checkout wins over the status-line file."""
    stages, result = board["stages"], {}
    for a in state.get("agents", []):
        if not a.get("sid"):
            continue
        stage = a.get("stage")
        name = stages[stage] if isinstance(stage, int) and 0 <= stage < len(stages) else ""
        where = os.path.join(board["checkout_root"], a["where"]) if a.get("where") else ""
        result[a["sid"]] = (name, where if where and os.path.exists(os.path.join(where, ".git")) else "")
    return result


async def board_state(table, now):
    """Each session's stage and checkout from the optional [board], read from its fixed URL or from a port its
    process listens on: the lowest, then the next one each time the answer is not the board's JSON."""
    board = CONFIG["board"]
    if not board:
        return {}
    if now - _board["at"] < BOARD_TTL:
        return _board["sessions"]
    _board["at"] = now
    url = board["url"]
    if not url:
        pid = next((p for p, info in table.items() if is_board(info[3], board["process"])), None)
        if pid != _board["pid"] or not _board["port"]:
            out = await run("/usr/sbin/lsof", "-a", "-nP", "-iTCP", "-sTCP:LISTEN", "-p", str(pid), "-Fpn") if pid else ""
            ports = listening_ports(out, {pid: pid}).get(pid) or [None]
            after = _board["failed"] if pid == _board["pid"] else 0
            _board.update(pid=pid, port=next((p for p in ports if p and p > after), ports[0]))
        url = f"http://127.0.0.1:{_board['port']}{board['path']}" if _board["port"] else ""
    body = await run("/usr/bin/curl", "-s", "--max-time", "3", url) if url else ""
    try:
        _board["sessions"] = board_sessions(json.loads(body), board)
    except (ValueError, AttributeError, TypeError):
        _board.update(sessions={}, failed=_board["port"] or 0, port=None)
    return _board["sessions"]


_window = {"id": None}


def session_name(name, profile, folder):
    """The iTerm session name (often set by a tab-title hook) without its leading state emoji,
    empty when it only repeats the profile or the folder."""
    name = re.sub(r"^[^\w\s]+\s+", "", name or "").strip()
    return "" if name in (profile, folder) else name


async def front_window_ttys(app):
    """tty -> (iTerm session id, session name, profile name), for the window in front (or the last one that was)."""
    window = app.current_terminal_window
    if window:
        _window["id"] = window.window_id
    window = window or next((w for w in app.terminal_windows if w.window_id == _window["id"]), None)
    result = {}
    for tab in window.tabs if window else []:
        for session in tab.sessions:
            tty, name, profile = await asyncio.gather(
                *(session.async_get_variable(v) for v in ("tty", "autoName", "profileName")))
            if tty:
                result[os.path.basename(tty)] = (session.session_id, name, profile)
    return result


def focused_session(app):
    """Id of the iTerm session the user is in: the current one of the key window, while iTerm is the active app."""
    window = app.current_terminal_window if app.app_active else None
    session = window.current_tab.current_session if window and window.current_tab else None
    return session.session_id if session else None


async def snapshot(app):
    if CONFIG["error"] or _reload["error"]:
        return {"error": CONFIG["error"] or _reload["error"]}
    try:
        return await collect(app)
    except Exception as e:
        frame = traceback.extract_tb(e.__traceback__)[-1]
        return {"error": T["error_at"].format(error=f"{type(e).__name__}: {e}", where=frame.name, line=frame.lineno)}


async def collect(app):
    per_account, table, ttys = await asyncio.gather(
        asyncio.gather(*(list_sessions(d) for _, d in CONFIG["accounts"])), processes(), front_window_ttys(app))
    now = time.time()
    focused = focused_session(app)
    board = await board_state(table, now)
    rows = []
    for (account, config_dir), sessions in zip(CONFIG["accounts"], per_account):
        _touched.update(s.get("sessionId") for s in sessions)
        for session in sessions:
            iterm = ttys.get(table.get(session.get("pid"), (0, ""))[1])
            if not iterm:
                continue
            iterm_id, name, profile = iterm
            stage, checkout = board.get(session["sessionId"], ("", ""))
            cwd = checkout or work_dir(session)
            folder = os.path.basename(cwd.rstrip("/")) or "~"
            path = transcript_path(config_dir, session["sessionId"])
            entries, mtime = read_tail(path) if path else ([], session["startedAt"] / 1000)
            prompted = last_prompt(session["sessionId"], entries)
            roots = codex_roots(table, session["pid"])
            rollouts = await find_rollouts(table, roots) if roots else {}
            rows.append({
                "pid": session["pid"],
                "cwd": cwd,
                "stage": stage,
                "status": session["status"],
                "account": account,
                "folder": folder,
                "name": session_name(name, profile, folder),
                "title": (read_head(path, first_prompt) if path else "") or session.get("name", ""),
                "model": last_model(entries),
                "step": claude_step(entries) if session["status"] == "busy" else "",
                "ago": format_ago(now - mtime),
                "started": session["startedAt"],
                "iterm": iterm_id,
                "alerts": [dict(a, ago=format_ago(now - a["at"]))
                           for a in pending_alerts(iterm_id, now if iterm_id == focused else prompted)],
                "workers": [dict(w, ago=format_ago(w["idle"]), stale=w["idle"] > 300)
                            for w in (subagents(path, now) if path else []) + codex_runs(roots, rollouts, now)],
            })
    branches, ports = await asyncio.gather(
        asyncio.gather(*(branch_of(r["cwd"]) for r in rows)), ports_by_session(table, [r["pid"] for r in rows]))
    for row, branch in zip(rows, branches):
        row.update(branch=branch, pr=cached_pr(row["cwd"], branch, now), ports=ports.get(row["pid"], []))
    prune_caches(now)
    return sorted(rows, key=lambda r: r["started"], reverse=True)


# Notifications. A loop looks at every iTerm window, not only the front one the page lists, and has iTerm2 post a
# notification for a session that starts waiting for you and for each new alert a hook wrote. State kept across reloads.
_notified = globals().setdefault("_notified", {"status": {}, "started": time.time()})


def due_notifications(state, sessions, alerts, focused, now):
    """[(iTerm session id, reason)] to notify at time `now`, for `sessions` [(Claude session id, iTerm session id,
    status)] and `alerts` {iTerm session id: hook alerts}. `state` remembers each session's last status (kept
    NOTIFY_FORGET seconds after it leaves the listing) and the alerts already handled per iTerm session; a session
    first seen already waiting, or an alert not newer than the panel's start, is not news, and the focused session
    is marked as handled without a notification. A change to waiting is held for one round: an alert notified for
    that iTerm session from NOTIFY_MERGE seconds before the change until then replaces it, since one event often
    gives both and the alert's text says more."""
    status, last_seen = state["status"], state.setdefault("last_seen", {})
    pending, alert_at = state.setdefault("pending", {}), state.setdefault("alert_at", {})
    handled = state.setdefault("handled", {})
    due, current = [], {}
    for session_id, iterm_id, now_status in sessions:
        current[session_id] = now_status
        if now_status == "waiting" and status.get(session_id, "waiting") != "waiting" and iterm_id != focused:
            pending[session_id] = (iterm_id, now)
        status[session_id] = now_status
        last_seen[session_id] = now
    for session_id in [k for k in status if k not in current and now - last_seen.setdefault(k, now) > NOTIFY_FORGET]:
        del status[session_id]
        del last_seen[session_id]
        pending.pop(session_id, None)
    for iterm_id, found in alerts.items():
        done = handled.setdefault(iterm_id, set())
        for alert in sorted((a for a in found if a["at"] > state["started"]), key=lambda a: a["at"]):
            key = (alert["at"], str(alert.get("text") or ""))
            if key in done:
                continue
            done.add(key)
            if key[1].strip() and iterm_id != focused:
                due.append((iterm_id, key[1]))
                alert_at[iterm_id] = now
    for session_id, (iterm_id, since) in list(pending.items()):
        if session_id not in current:
            continue  # missing from the listing for now
        if current[session_id] != "waiting" or iterm_id == focused:
            del pending[session_id]  # answered, or looked at before the round that would post it
        elif since < now:
            del pending[session_id]
            if alert_at.get(iterm_id, -NOTIFY_MERGE - 1) < since - NOTIFY_MERGE:
                due.append((iterm_id, T["notify_waiting"]))
    return due


def cap(text, limit):
    return text if len(text) <= limit else text[:limit - 1] + "…"


def notification_text(name, reason):
    """"<name> — <reason>" for OSC 9, without controls (the text comes from files any hook writes). The name is cut
    to NOTIFY_NAME characters on its own, so that a long one never pushes the reason out, then the whole to
    NOTIFY_MAX."""
    def clean(text):
        return " ".join(CONTROLS.sub(" ", text).split())
    return cap(f"{cap(clean(name), NOTIFY_NAME)} — {clean(reason)}", NOTIFY_MAX)


async def iterm_ttys(app):
    """iTerm session id -> tty name, for the sessions of every window."""
    sessions = [s for window in app.terminal_windows for tab in window.tabs for s in tab.sessions]
    ttys = await asyncio.gather(*(s.async_get_variable("tty") for s in sessions))
    return {s.session_id: os.path.basename(tty) for s, tty in zip(sessions, ttys) if tty}


async def post_notification(app, iterm_id, owner, reason):
    """Injects OSC 9 into the iTerm session, so that iTerm2 posts the notification and a click brings the tab back.
    The name is the card's: session name, else first prompt, else folder."""
    session = app.get_session_by_id(iterm_id)
    if not session:
        return
    name, profile = await asyncio.gather(*(session.async_get_variable(v) for v in ("autoName", "profileName")))
    folder = title = ""
    if owner:
        claude_session, config_dir = owner
        folder = os.path.basename(work_dir(claude_session).rstrip("/")) or "~"
        path = transcript_path(config_dir, claude_session["sessionId"])
        title = (read_head(path, first_prompt) if path else "") or claude_session.get("name", "")
    label = session_name(name, profile, folder) or title or folder or profile or "Claude"
    await session.async_inject(b"\x1b]9;" + notification_text(label, reason).encode("utf-8", "replace") + b"\x07")


async def notify_round(app):
    """One look at all windows; posts what due_notifications says. Does nothing while notifications are off."""
    if CONFIG["error"] or not CONFIG["notifications"]:
        # what happens while off is not news later
        _notified.clear()
        _notified.update(status={}, started=time.time())
        return
    per_account, table, ttys = await asyncio.gather(
        asyncio.gather(*(list_sessions(d) for _, d in CONFIG["accounts"])), processes(), iterm_ttys(app))
    by_tty = {tty: iterm_id for iterm_id, tty in ttys.items()}
    sessions, owners = [], {}
    for (_, config_dir), listed in zip(CONFIG["accounts"], per_account):
        for session in listed:
            iterm_id = by_tty.get(table.get(session.get("pid"), (0, ""))[1])
            if iterm_id:
                sessions.append((session["sessionId"], iterm_id, session.get("status")))
                owners[iterm_id] = (session, config_dir)
    alerts = {i: found for i in ttys if (found := pending_alerts(i, 0, remove=False))}
    # a session's record stays while its alert file exists and the session does, even if it left the windows for a round
    for key in ("handled", "alert_at"):
        for iterm_id in [i for i in _notified.get(key, {})
                         if not os.path.exists(alerts_path(i)) or not app.get_session_by_id(i)]:
            del _notified[key][iterm_id]
    for iterm_id, reason in due_notifications(_notified, sessions, alerts, focused_session(app), time.time()):
        try:
            await post_notification(app, iterm_id, owners.get(iterm_id), reason)
        except Exception as error:  # a notification must never stop the others or the loop
            print(f"Notification failed: {error!r}")


async def notify_loop(app):
    """Runs notify_round for as long as the script runs, each round with the code live() loaded."""
    last = ""
    while True:
        try:
            await live().notify_round(app)
            last = ""
        except Exception as error:
            if repr(error) != last:  # once per distinct error, not every round
                print(f"Notification check failed: {error!r}")
            last = repr(error)
        await asyncio.sleep(NOTIFY_POLL)


PAGE_TEMPLATE = r"""<!doctype html>
<html lang="__LANG__"><head><meta charset="utf-8"><title>Claude</title>
<style>
:root { --bg:#f6f6f7; --row:#ffffff; --row-hover:#ececef; --text:#1d1d1f; --muted:#6e6e73; --line:#dcdce0;
        --busy:#d97757; --idle:#2f9e5b; --codex:#5b7fd9; --stale:#d1453b; --note:#b7791f; --note-bg:#fdf3dc; --merged:#8250df; }
@media (prefers-color-scheme: dark) {
  :root { --bg:#1e1e1e; --row:#282829; --row-hover:#323234; --text:#e8e8ea; --muted:#8e8e93; --line:#3a3a3c;
          --busy:#e8895f; --idle:#4cc77a; --codex:#7f9cf0; --stale:#f0625a; --note:#e0a83a; --note-bg:#3a3122; --merged:#a371f7; }
}
* { box-sizing:border-box; }
body { margin:0; padding:8px; background:var(--bg); color:var(--text);
       font:12px/1.35 -apple-system, BlinkMacSystemFont, "SF Pro Text", sans-serif; }
.card { padding:7px 8px; margin-bottom:5px; background:var(--row); border:1px solid var(--line); border-radius:8px; cursor:pointer; }
.card:hover { background:var(--row-hover); }
.line { display:grid; grid-template-columns:14px 1fr auto; gap:0 8px; align-items:center; }
.title { white-space:nowrap; overflow:hidden; text-overflow:ellipsis; font-weight:500; }
.sub { white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.small { color:var(--muted); font-size:11px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.indent { grid-column:2 / 4; }
.dot { width:10px; height:10px; border-radius:50%; }
.busy > .line .dot { background:var(--busy); animation:pulse 1.2s ease-in-out infinite; }
.idle > .line .dot { border:2px solid var(--idle); }
.waiting > .line .dot { background:var(--stale); }
.waiting { border-color:var(--stale); }
.workers { margin-top:3px; padding-left:5px; }
.worker { position:relative; padding:3px 0 3px 14px; }
.worker::before { content:""; position:absolute; left:0; top:0; bottom:0; border-left:1px solid var(--line); }
.worker:last-child::before { bottom:auto; height:11px; }
.worker::after { content:""; position:absolute; left:0; top:11px; width:9px; border-top:1px solid var(--line); }
.worker .dot { width:8px; height:8px; margin-left:1px; background:var(--busy); animation:pulse 1.2s ease-in-out infinite; }
.worker.codex .dot { background:var(--codex); }
.worker .title { font-weight:400; }
.stale .dot { background:var(--stale) !important; animation:none; }
.stale .when { color:var(--stale); font-weight:600; }
@keyframes pulse { 50% { opacity:.35; } }
.empty { color:var(--muted); padding:12px 4px; }
.meta { display:flex; gap:6px; }
.meta > span { flex:none; }
.meta > .branch { flex:0 1 auto; min-width:0; overflow:hidden; text-overflow:ellipsis; }
.stage { padding:0 5px; border:1px solid var(--line); border-radius:4px; color:var(--text); }
.pr { font-weight:600; }
.pr.open { color:var(--idle); }
.pr.merged { color:var(--merged); }
.pr.closed { color:var(--stale); }
.right { display:flex; align-items:center; gap:5px; }
.bubble { border:0; border-radius:9px; padding:1px 6px; background:var(--note); color:#fff; font-family:inherit; font-size:11px; font-weight:600; line-height:16px; cursor:pointer; }
.card { position:relative; }
.pop { position:absolute; top:24px; left:4px; right:4px; z-index:5; padding:8px 9px; border:1px solid var(--note);
       border-radius:8px; background:var(--note-bg); box-shadow:0 6px 18px rgba(0,0,0,.3); overflow-wrap:anywhere; cursor:default; }
.note + .note { margin-top:4px; padding-top:4px; border-top:1px solid var(--line); }
.actions { display:flex; justify-content:flex-end; gap:6px; margin-top:7px; }
.actions button { border:1px solid var(--line); border-radius:5px; padding:1px 8px; background:var(--row); color:var(--text);
                  font-family:inherit; font-size:11px; cursor:pointer; }
.update { padding:7px 8px; margin-bottom:6px; border:1px solid var(--note); border-radius:8px; background:var(--note-bg); }
.update code { display:block; margin-top:4px; font:11px ui-monospace, Menlo, monospace; overflow-wrap:anywhere; user-select:all; }
</style></head>
<body><div id="update"></div><div id="list"></div>
<script>
const T = __STRINGS__;
const list = document.getElementById("list");
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const empty = text => `<div class="empty">${esc(text)}</div>`;
list.innerHTML = empty(T.loading);
const worker = w => `
  <div class="line worker ${w.kind === "codex" ? "codex" : ""} ${w.stale ? "stale" : ""}" title="${esc(w.title)}">
    <span class="dot"></span><span class="title">${esc(w.kind === "codex" ? "Codex" + (w.title ? ": " + w.title : "") : w.title || T.agent)}</span>
    <span class="small when">${esc(w.ago)}</span>
    <span class="small indent">${esc(w.step || "")}</span>
  </div>`;
// alerts stay on the server until the next prompt in that session; "mark read" hides them here before that
let open = null, read = {};
try { read = JSON.parse(localStorage.getItem("read") || "{}"); } catch (e) {}
const unread = r => (r.alerts || []).filter(a => a.at > (read[r.iterm] || 0));
const notes = (r, alerts) => open !== r.iterm || !alerts.length ? "" : `
  <div class="pop">${alerts.map(a => `<div class="note"><span class="small">${esc(a.ago)}</span> ${esc(a.text)}</div>`).join("")}
    <div class="actions"><button data-act="close">${esc(T.close)}</button>
      <button data-act="read" data-last="${esc(Math.max(...alerts.map(a => a.at)))}">${esc(T.mark_read)}</button></div></div>`;
// the update line: a question, a new version, an update under way or its outcome; closing it hides that one
const banner = document.getElementById("update");
let dismissed = [], answerError = "";
try { dismissed = JSON.parse(localStorage.getItem("update-dismissed") || "[]"); } catch (e) {}
if (!Array.isArray(dismissed)) dismissed = [];
function showUpdate(u) {
  const key = u ? u.kind + ":" + (u.version || "") : "";
  let html = "";
  if (u && !dismissed.includes(key)) {
    if (u.kind === "ask") {
      html = `${esc(T.update_ask)}${answerError ? `<div class="small">${esc(answerError)}</div>` : ""}<div class="actions"><button data-answer="off">${esc(T.update_no)}</button>
        <button data-answer="auto">${esc(T.update_yes)}</button></div>`;
    } else {
      const text = {available: T.update_available, installing: T.update_installing, failed: T.update_failed,
                    done: T.update_done, config: T.update_config, notifications_config: T.notifications_config}[u.kind] || "";
      html = esc(text.replace("{version}", () => u.version).replace("{log}", () => u.log || ""));
      if (u.command) html += ` ${esc(T.update_command)}<code>${esc(u.command)}</code>`;
      if (answerError && u.install) html += `<div class="small">${esc(answerError)}</div>`;
      const now = u.install ? `<button data-answer="now">${esc(u.kind === "failed" ? T.update_retry : T.update_now)}</button>` : "";
      if (u.kind !== "installing") html += `<div class="actions"><button data-dismiss="${esc(key)}">${esc(T.close)}</button>${now}</div>`;
    }
  }
  // redrawn only when it changes, so a selection in the command survives the refreshes
  if (banner.dataset.html !== html) {
    banner.innerHTML = html ? `<div class="update">${html}</div>` : "";
    banner.dataset.html = html;
  }
}
banner.addEventListener("click", e => {
  const button = e.target.closest("button");
  if (!button) return;
  if (button.dataset.answer) {
    answerError = "";
    fetch("updates/" + button.dataset.answer, {method: "POST", headers: {"X-Claude-Sidebar": "1"}})
      .then(async r => { if (!r.ok) throw new Error(await r.text()); })
      .catch(e => { answerError = T.panel_error.replace("{error}", () => e.message); })
      .then(refresh);
    return;
  }
  dismissed = [...dismissed.filter(k => k !== button.dataset.dismiss), button.dataset.dismiss].slice(-20);
  try { localStorage.setItem("update-dismissed", JSON.stringify(dismissed)); } catch (e) {}
  showUpdate(null);
});
let version = null, rows = null;
function render() {
  list.innerHTML = rows.length ? rows.map(r => { const alerts = unread(r); return `
      <div class="card ${esc(r.status)}" data-iterm="${esc(r.iterm)}" title="${esc(r.title)}">
        <div class="line">
          <span class="dot"></span><span class="title">${esc(r.name || r.title || r.folder)}</span>
          <span class="right">${alerts.length ? `<button class="bubble" data-act="toggle" title="${esc(alerts[alerts.length - 1].text)}">💬${alerts.length > 1 ? " " + alerts.length : ""}</button>` : ""}<span class="small">${esc(r.ago)}</span></span>
          ${r.name && r.title ? `<span class="sub indent">${esc(r.title)}</span>` : ""}
          <span class="small indent">${esc([r.folder, r.model.replace(/^claude-/, ""), r.step].filter(Boolean).join(" · "))}</span>
          ${r.stage || r.branch || r.ports.length ? `<span class="small indent meta">
            ${r.stage ? `<span class="stage">${esc(r.stage)}</span>` : ""}
            ${r.branch ? `<span class="branch" title="${esc(r.branch)}">⎇ ${esc(r.branch)}</span>` : ""}
            ${r.pr ? `<span class="pr ${esc(r.pr.state)}">#${esc(r.pr.number)} ${esc(T["pr_" + r.pr.state] || "")}</span>` : ""}
            ${r.ports.map(p => `<span>:${esc(p)}</span>`).join("")}</span>` : ""}
        </div>
        ${notes(r, alerts)}
        ${r.workers.length ? '<div class="workers">' + r.workers.map(worker).join("") + "</div>" : ""}
      </div>`; }).join("") : empty(T.no_sessions);
}
async function refresh() {
  try {
    const response = await fetch("api", {cache: "no-store"});
    const current = response.headers.get("X-Version");
    if (version && current !== version) return location.reload();
    version = current;
    const data = await response.json();
    showUpdate(data.update);
    // a server started before the update line returns the cards alone
    rows = data.rows ?? data;
    if (rows.error) {
      list.innerHTML = empty(T.panel_error.replace("{error}", () => rows.error));
      rows = [];
      return;
    }
    render();
  } catch (e) {
    list.innerHTML = empty(T.unreachable);
  }
}
list.addEventListener("click", e => {
  const card = e.target.closest(".card");
  if (!card) return;
  const id = card.dataset.iterm, button = e.target.closest("[data-act]");
  if (!button) return e.target.closest(".pop") ? null : fetch("activate/" + encodeURIComponent(id), {method: "POST", headers: {"X-Claude-Sidebar": "1"}});
  const act = button.dataset.act;
  open = act === "toggle" && open !== id ? id : null;
  if (act === "read") {
    read[id] = Number(button.dataset.last);
    try { localStorage.setItem("read", JSON.stringify(read)); } catch (e) {}
  }
  render();
});
refresh();
setInterval(refresh, 2000);
</script></body></html>"""


def page(language):
    strings = json.dumps(STRINGS[language], ensure_ascii=False).replace("</", "<\\/")
    return PAGE_TEMPLATE.replace("__LANG__", language).replace("__STRINGS__", strings).encode()


PAGE = page(CONFIG["language"])


def version():
    """Changes when this file or the config file changes."""
    try:
        config = os.path.getmtime(CONFIG_PATH)
    except OSError:
        config = 0
    return f"{os.path.getmtime(__file__)}-{config}"


LOADED_AT = version()
# the last version a reload was tried for and its error, kept across reloads
_reload = globals().setdefault("_reload", {"tried": "", "error": ""})


def live():
    """This module, reloaded when its file or the config changed, so edits apply without restarting the iTerm script.
    A reload that fails is not retried until the next change, and its error is shown in the panel."""
    module = sys.modules[__name__]
    try:
        current = module.version()
    except OSError:
        return module
    if current in (module.LOADED_AT, _reload["tried"]):
        return module
    _reload["tried"] = current
    try:
        module = importlib.reload(module)
        _reload["error"] = ""
    except Exception as e:
        _reload["error"] = f"{type(e).__name__}: {e}"
    return module


def strip_token(path, token):
    """The path after its /<token>/ prefix, or None when the prefix is missing or wrong (compared in constant time)."""
    first, slash, rest = path[1:].partition("/")
    if not path.startswith("/") or not slash or not hmac.compare_digest(first.encode(), token.encode()):
        return None
    return "/" + rest


async def read_request(reader):
    """(method, path, headers) of an HTTP request, or None when it has more than MAX_HEADERS header lines."""
    request = (await reader.readline()).decode("latin-1").split()
    headers, count = {}, 0
    while (line := await reader.readline()) not in (b"\r\n", b"\n", b""):
        count += 1
        if count > MAX_HEADERS:
            return None
        name, _, value = line.decode("latin-1").partition(":")
        headers[name.strip().lower()] = value.strip()
    return request[0] if request else "", request[1] if len(request) > 1 else "/", headers


def check_request(method, path, headers, port, token=None):
    """Empty when the request may be served, else the HTTP status to refuse it with. Only this panel's Host values
    pass (DNS rebinding); the path must start with /<token>/ (a server started before the token existed passes
    none); /activate and /updates need a POST from the panel's own page, with its custom header."""
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    if headers.get("host", "").lower() not in hosts:
        return "403 Forbidden"
    if token is not None:
        path = strip_token(path, token)
        if path is None:
            return "404 Not Found"
    if path.startswith(("/activate/", "/updates/")):
        if method != "POST":
            return "405 Method Not Allowed"
        origin = headers.get("origin")
        if origin is not None and origin.lower() not in {"http://" + h for h in hosts}:
            return "403 Forbidden"
        if headers.get(ACTIVATE_HEADER) != "1":
            return "403 Forbidden"
    return ""


async def serve(app, token):
    lock = asyncio.Lock()
    cache = {"at": 0, "body": b"[]"}
    port = CONFIG["port"]

    async def handle(reader, writer):
        try:
            try:
                request = await asyncio.wait_for(read_request(reader), 5)
            except (TimeoutError, ValueError):
                request = None
            if not request:
                return
            method, path, headers = request
            module = live()
            status, ctype, body = "200 OK", "text/html; charset=utf-8", module.PAGE
            refused = module.check_request(method, path, headers, port, token)
            path = module.strip_token(path, token)
            if refused:
                status, ctype, body = refused, "text/plain", refused.encode()
            elif path == "/api":
                async with lock:
                    if time.time() - cache["at"] > 1.5:
                        cache["body"] = json.dumps(await module.api_body(app)).encode()
                        cache["at"] = time.time()
                ctype, body = "application/json", cache["body"]
            elif path.startswith("/activate/"):
                session = app.get_session_by_id(unquote(path.split("/")[2]))
                if session:
                    await session.async_activate(select_tab=True, order_window_front=True)
                    await app.async_activate()
                ctype, body = "text/plain", b"ok"
            elif path.startswith("/updates/"):
                status, text = module.update_answer(path.split("/")[2])
                ctype, body = "text/plain; charset=utf-8", text.encode()
                cache["at"] = 0  # the next /api shows the answer
            elif path != "/":
                status, ctype, body = "404 Not Found", "text/plain", b"not found"
            writer.write(f"HTTP/1.1 {status}\r\nContent-Type: {ctype}\r\nContent-Length: {len(body)}\r\n"
                         f"X-Version: {module.LOADED_AT}\r\n"
                         "Content-Security-Policy: frame-ancestors 'none'\r\nX-Frame-Options: DENY\r\n"
                         "Cache-Control: no-store\r\nConnection: close\r\n\r\n".encode() + body)
            await writer.drain()
        finally:
            writer.close()

    return await asyncio.start_server(handle, "127.0.0.1", port)


# Updates. Once the user agreed in the panel, or the config's `updates` says so, the panel asks GitHub for its latest
# release every 6 hours. With Homebrew, "auto" installs it with `brew upgrade` and has iTerm2 start the panel again;
# otherwise, and with "notify", the panel shows the command to run.
VERSION = "0.4.0"
REPO = "filnik/iterm-claude-sidebar"
CASK = "iterm-claude-sidebar"
UPDATE_EVERY = 6 * 3600
UPDATE_RETRY = 600
UPDATE_FIRST_CHECK = 60
UPDATE_POLL = 30
UPDATER_TIMEOUT = 1800
OSASCRIPT = "/usr/bin/osascript"
UPDATES_PATH = os.path.expanduser("~/.config/claude-sidebar/updates.json")
UPDATE_LOG = os.path.expanduser("~/.cache/claude-sidebar/update.log")
# Shell scripts the panel runs detached, so that they outlive it. The launcher iTerm2 started is in CLAUDE_SIDEBAR_LINK
# and its name in iTerm2's Scripts folder in CLAUDE_SIDEBAR_SCRIPT, never in arguments: the cask's postflight
# signals every process whose command line ends with the launcher. relaunch stops the panel ($1, its pid), waits
# for it to free the port, at most 5 seconds, and has iTerm2 start it again with osascript ($2).
RELAUNCH = r"""
relaunch() {
  kill "$1" 2>/dev/null
  n=0
  while kill -0 "$1" 2>/dev/null && [ "$n" -lt 50 ]; do sleep 0.1; n=$((n + 1)); done
  "$2" -e 'on run argv' -e 'tell application "iTerm2" to launch API script named (item 1 of argv)' -e 'end run' \
    "$CLAUDE_SIDEBAR_SCRIPT"
}
"""
# $1 brew, $2 the panel's pid, $3 osascript. After the upgrade, when the launcher's link moved to the new version or
# the postflight stopped the panel, it stops what is left and has iTerm2 start the panel.
UPDATER = RELAUNCH + r"""
before=$(readlink "$CLAUDE_SIDEBAR_LINK" 2>/dev/null)
"$1" update --quiet || echo "brew update failed: upgrading with the taps as they are"
HOMEBREW_NO_AUTO_UPDATE=1 "$1" upgrade --cask iterm-claude-sidebar
status=$?
if [ "$(readlink "$CLAUDE_SIDEBAR_LINK" 2>/dev/null)" != "$before" ] || ! kill -0 "$2" 2>/dev/null; then
  relaunch "$2" "$3" || status=1
fi
exit $status
"""
# $1 the panel's pid, $2 osascript: after an upgrade made by hand, starts the version brew just linked.
RESTARTER = RELAUNCH + 'relaunch "$1" "$2"\n'
# kept across reloads: when the next check is due, the latest release seen, the update under way or failed, and
# the update loop's task, which must stay referenced to keep running
_updates = globals().setdefault("_updates", {"due": 0, "latest": "", "installing": "", "failed": "", "notice": ""})
_background = globals().setdefault("_background", set())


def parse_version(text):
    """(major, minor, patch) of "1.2.3" or "v1.2.3", else None."""
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", str(text).strip())
    return tuple(int(n) for n in match.groups()) if match else None


def is_newer(candidate, than):
    new, old = parse_version(candidate), parse_version(than)
    return bool(new and old and new > old)


def install_kind(path=None):
    """"brew" when this file is in the cask's folder, "git" in a clone (or worktree), else ""."""
    real = os.path.realpath(path or __file__)
    if f"/Caskroom/{CASK}/" in real:
        return "brew"
    return "git" if os.path.exists(os.path.join(os.path.dirname(real), ".git")) else ""


def launcher():
    """(the launcher iTerm2 started, or "", its name in iTerm2's Scripts folder), to start it again after an
    upgrade."""
    path = os.path.abspath(sys.argv[0]) if sys.argv and sys.argv[0] else ""
    if os.path.basename(path) != "claude_panel.py":
        return "", "AutoLaunch/claude_panel.py"
    _, found, name = path.rpartition("/Scripts/")
    return path, name if found else "AutoLaunch/claude_panel.py"


def read_updates():
    """The update state the panel keeps: the user's answer, the last version that ran, the last check and its
    result, and the last upgrade tried."""
    try:
        with open(UPDATES_PATH) as f:
            state = json.load(f)
    except (OSError, ValueError):
        return {}
    return state if isinstance(state, dict) else {}


def write_updates(state):
    os.makedirs(os.path.dirname(UPDATES_PATH), exist_ok=True)
    with open(UPDATES_PATH + ".tmp", "w") as f:
        json.dump(state, f)
    os.replace(UPDATES_PATH + ".tmp", UPDATES_PATH)


def number(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def update_mode(state):
    """auto, notify, off or ask: "off" while the config cannot be used, so that its error never turns updates on;
    else the config's `updates`, else the user's answer in the panel, else "ask"."""
    if CONFIG["error"] or CONFIG["updates_invalid"]:
        return "off"
    consent = state.get("consent")
    return CONFIG["updates"] or (consent if consent in ("auto", "off") else "ask")


def update_answer(answer):
    """Stores the user's answer to the panel's question, "auto" or "off", or with "now" updates at once:
    (HTTP status, text) of the reply. A yes checks at the next round."""
    if answer == "now":
        return update_now()
    if answer not in ("auto", "off"):
        return "400 Bad Request", "bad request"
    state = read_updates()
    state["consent"] = answer
    try:
        write_updates(state)
    except OSError as error:
        return "500 Internal Server Error", f"{UPDATES_PATH.replace(os.path.expanduser('~'), '~', 1)}: {error}"
    if answer == "auto":
        _updates["due"] = 0
    return "200 OK", "ok"


def update_now():
    """The page's Update now, or Try again after a failure: installs the latest release at once, in any mode and
    past the 6 hours between attempts, with brew in the cask's folder or with git in a clone. Must run in the
    server's event loop, where the update goes on after the reply."""
    latest, kind = _updates["latest"], install_kind()
    if _updates["installing"]:
        return "200 OK", "ok"  # a second click
    if kind not in ("brew", "git") or not is_newer(latest, VERSION):
        return "400 Bad Request", "bad request"
    state = read_updates()
    state["attempt"] = {"version": latest, "at": time.time()}
    try:
        write_updates(state)
    except OSError:
        pass  # asked for: the update runs, the next automatic attempt may come sooner
    _updates.update(failed="", installing=latest)  # now, so that the next /api already shows it
    task = asyncio.ensure_future(install_update(latest) if kind == "brew" else pull_update(latest))
    _background.add(task)
    task.add_done_callback(_background.discard)
    return "200 OK", "ok"


async def latest_release():
    """The version of the latest GitHub release, or "" when GitHub cannot be asked."""
    out = await run("/usr/bin/curl", "-fsS", "--max-time", "10", "-H", "Accept: application/vnd.github+json",
                    f"https://api.github.com/repos/{REPO}/releases/latest")
    try:
        tag = str(json.loads(out)["tag_name"])
    except (ValueError, KeyError, TypeError):
        return ""
    return tag.lstrip("v") if parse_version(tag) else ""


def update_start(now):
    """At each start: the "updated" notice when this version is newer than the last one that ran, the latest
    release the last check found, and the next check: a minute from now, or 6 hours after the last one."""
    state = read_updates()
    seen = state.get("seen", "")
    if is_newer(VERSION, seen):
        _updates["notice"] = VERSION
    if parse_version(state.get("latest", "")):
        _updates["latest"] = state["latest"]
    if seen != VERSION:
        state["seen"] = VERSION
        try:
            write_updates(state)
        except OSError:
            pass
    checked = number(state.get("checked"))
    soonest = now + UPDATE_FIRST_CHECK
    _updates["due"] = soonest if checked is None else max(soonest, checked + UPDATE_EVERY)


def log_update(text):
    try:
        os.makedirs(os.path.dirname(UPDATE_LOG), exist_ok=True)
        with open(UPDATE_LOG, "a") as f:
            f.write(text + "\n")
    except OSError:
        pass


async def install_update(version):
    """Runs UPDATER detached, so that it outlives the panel, and waits for it, at most UPDATER_TIMEOUT. UPDATER stops
    the panel when brew upgraded it: still running at the end means brew upgraded nothing, for an error (failed) or
    because the tap does not have the release yet (exit 0, tried again at a later check)."""
    _updates.update(failed="", installing=version)
    code = -1
    try:
        brew = find_binary(None, "brew")
        os.makedirs(os.path.dirname(UPDATE_LOG), exist_ok=True)  # missing until the panel first writes to it
        with open(UPDATE_LOG, "w") as log:
            if not brew:
                log.write(f"brew not found on PATH or in {', '.join(SEARCH_DIRS)}\n")
                return
            link, script = launcher()
            proc = await asyncio.create_subprocess_exec(
                "/bin/sh", "-c", UPDATER, "sh", brew, str(os.getpid()), OSASCRIPT,
                env=dict(os.environ, CLAUDE_SIDEBAR_LINK=link, CLAUDE_SIDEBAR_SCRIPT=script),
                stdin=asyncio.subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
        try:
            code = await asyncio.wait_for(proc.wait(), UPDATER_TIMEOUT)
        except TimeoutError:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
                await asyncio.wait_for(proc.wait(), 5)
            except (ProcessLookupError, TimeoutError):
                pass
            log_update(f"stopped after {UPDATER_TIMEOUT} seconds")
    except OSError as error:
        log_update(f"could not run the update: {error}")
    finally:
        _updates["installing"] = ""
        if code:
            _updates["failed"] = version


PULL_TIMEOUT = 120


async def pull_update(version, folder=None):
    """Update now in a clone: `git pull --ff-only` in its folder, output in UPDATE_LOG, then the panel starts again,
    as after brew: live reload alone would leave out changes to main(), serve() and the launcher. A failure, a
    non-zero exit or PULL_TIMEOUT, shows Could not update."""
    _updates.update(failed="", installing=version)
    folder = folder or os.path.dirname(os.path.realpath(__file__))
    code = -1
    try:
        os.makedirs(os.path.dirname(UPDATE_LOG), exist_ok=True)
        with open(UPDATE_LOG, "w") as log:
            proc = await asyncio.create_subprocess_exec(
                GIT, "-C", folder, "pull", "--ff-only", env=dict(os.environ, GIT_TERMINAL_PROMPT="0"),
                stdin=asyncio.subprocess.DEVNULL, stdout=log, stderr=log)
        try:
            code = await asyncio.wait_for(proc.wait(), PULL_TIMEOUT)
        except TimeoutError:
            proc.kill()
            await proc.wait()
            log_update(f"stopped after {PULL_TIMEOUT} seconds")
    except OSError as error:
        log_update(f"could not run the update: {error}")
    finally:
        _updates["installing"] = ""
        if code:
            _updates["failed"] = version
    if not code:
        restart_after_upgrade()  # the new start says Updated to …


async def update_tick(now):
    """Asks GitHub for the latest release when a check is due, again after UPDATE_RETRY when GitHub did not answer;
    in "auto" mode with Homebrew, installs a newer one. An upgrade is tried at most once per UPDATE_EVERY, also
    across restarts."""
    if update_mode(read_updates()) in ("ask", "off") or now < _updates["due"] or _updates["installing"]:
        return
    latest = await latest_release()
    _updates["due"] = now + (UPDATE_EVERY if latest else UPDATE_RETRY)
    if not latest:
        return
    _updates["latest"] = latest
    state = read_updates()  # again: the user may have answered while GitHub was asked
    tried = number((state.get("attempt") or {}).get("at") if isinstance(state.get("attempt"), dict) else None)
    install = (update_mode(state) == "auto" and install_kind() == "brew" and is_newer(latest, VERSION)
               and not (tried is not None and now - tried < UPDATE_EVERY))
    state.update(checked=now, latest=latest)
    if install:
        state["attempt"] = {"version": latest, "at": now}
    try:
        write_updates(state)
    except OSError:
        return  # with no record of the attempt, an upgrade could repeat at every start
    if install:
        await install_update(latest)


def restart_after_upgrade(pid=None):
    """SIGUSR1, which the cask's postflight sends once brew linked a new version, and a git pull of Update now:
    runs RESTARTER, which stops this panel and has iTerm2 start the new one. Ignored while the panel's own update runs, as UPDATER starts it then,
    and once a restart is under way. The signal stops versions before 0.3.1, which do not handle it."""
    if _updates["installing"] or _updates.get("restarting"):
        return
    _updates["restarting"] = True
    try:
        os.makedirs(os.path.dirname(UPDATE_LOG), exist_ok=True)
        with open(UPDATE_LOG, "a") as log:
            log.write("a new version is in place: starting the panel again\n")
            log.flush()
            _background.add(subprocess.Popen(
                ["/bin/sh", "-c", RESTARTER, "sh", str(pid or os.getpid()), OSASCRIPT],
                env=dict(os.environ, CLAUDE_SIDEBAR_SCRIPT=launcher()[1]),
                stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True))
    except OSError as error:
        _updates["restarting"] = False
        print(f"Could not start the panel again: {error!r}")


def update_banner():
    """What the panel's update line shows, or None. With updates off, only the notice of an update already made."""
    if _updates["installing"]:
        return {"kind": "installing", "version": _updates["installing"]}
    if CONFIG["updates_invalid"]:
        return {"kind": "config"}
    mode = update_mode(read_updates())
    if mode == "ask":
        return {"kind": "ask"}
    # with brew or a clone, a button updates; anywhere else, the page links the release
    can_install = install_kind() in ("brew", "git")
    if mode != "off" and _updates["failed"]:
        return {"kind": "failed", "version": _updates["failed"],
                "log": UPDATE_LOG.replace(os.path.expanduser("~"), "~", 1), "install": can_install}
    if mode != "off" and is_newer(_updates["latest"], VERSION):
        if can_install:
            return {"kind": "available", "version": _updates["latest"], "install": True}
        return {"kind": "available", "version": _updates["latest"],
                "command": f"https://github.com/{REPO}/releases/latest"}
    if _updates["notice"]:
        return {"kind": "done", "version": _updates["notice"]}
    if CONFIG["notifications_invalid"]:
        return {"kind": "notifications_config"}
    return None


async def api_body(app):
    """What /api returns: the cards, or the error that stops them, and the update line."""
    return {"rows": await snapshot(app), "update": update_banner()}


async def update_loop():
    """Runs the update checks for as long as the script runs, each round with the code live() loaded."""
    try:
        live().update_start(time.time())
    except Exception as error:
        print(f"Update start failed: {error!r}")
    while True:
        try:
            await live().update_tick(time.time())
        except Exception as error:  # a check must never stop the panel
            print(f"Update check failed: {error!r}")
        await asyncio.sleep(UPDATE_POLL)


async def iterm_setting(key):
    """One of iTerm2's settings as `defaults read` prints it: "" when it is not set, None when it cannot be read."""
    proc = None
    try:
        proc = await asyncio.create_subprocess_exec(
            DEFAULTS, "read", ITERM_DOMAIN, key, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        out, err = await asyncio.wait_for(proc.communicate(), SETTING_TIMEOUT)
    except (OSError, TimeoutError):
        if proc and proc.returncode is None:
            try:
                proc.kill()
                await proc.wait()
            except ProcessLookupError:
                pass
        return None
    if proc.returncode == 0:
        return out.decode("utf-8", "replace").strip()
    return "" if b"does not exist" in err else None


def has_tool(registry):
    """Whether `defaults read` text of iTerm2's NoSyncDynamicTools has the panel's key, quoted or not."""
    return re.search(rf'^\s*"?{re.escape(TOOL_ID)}"?\s*=', registry, re.M) is not None


async def open_toolbelt(connection, hide_profiles):
    """Shows the Toolbelt of the front window and, with hide_profiles, unticks the Profiles tool. The menu items
    need a window, so each waits up to WINDOW_WAIT seconds for one. Never fails: what it cannot do is printed to
    the script's Console, and the setup guide has the manual steps."""
    import iterm2
    menu = iterm2.MainMenu
    wanted = ({"Toolbelt.Profiles": False} if hide_profiles else {}) | {"Show Toolbelt": True}
    for item, ticked in wanted.items():
        try:
            deadline = time.monotonic() + WINDOW_WAIT
            state = await menu.async_get_menu_item_state(connection, item)
            while state.checked != ticked and not state.enabled and time.monotonic() < deadline:
                await asyncio.sleep(WINDOW_POLL)
                state = await menu.async_get_menu_item_state(connection, item)
            if state.checked != ticked:
                await menu.async_select_menu_item(connection, item)
                if (await menu.async_get_menu_item_state(connection, item)).checked != ticked:
                    raise RuntimeError("the menu item did not change")
        except Exception as error:  # the panel works without it, so it must not stop the script
            print(f"Could not set {item!r}, set it in View > Toolbelt: {error!r}")


async def main(connection):
    import iterm2
    # first, as the signal stops a script that does not handle it
    asyncio.get_running_loop().add_signal_handler(signal.SIGUSR1, lambda: live().restart_after_upgrade())
    app = await iterm2.async_get_app(connection)
    # a new secret at each start: only iTerm2, which gets the URL, can reach the server
    token = secrets.token_urlsafe()
    await serve(app, token)
    # iTerm2 ticks a newly registered tool by itself, next to Profiles when the user never picked tools; so the
    # first start also opens the Toolbelt and, in that case, drops Profiles to show the panel alone. Registering
    # adds the panel to NoSyncDynamicTools, so read it before; a setting that cannot be read means "not first".
    registry = await iterm_setting("NoSyncDynamicTools")
    first_start = registry is not None and not has_tool(registry)
    tools_never_picked = first_start and await iterm_setting("ToolbeltTools") == ""
    await iterm2.tool.async_register_web_view_tool(
        connection, "Claude", TOOL_ID, False, f"http://127.0.0.1:{CONFIG['port']}/{token}/")
    # main() must return: iterm2.run_forever ends the script when iTerm2 quits only after main() returned
    for coroutine in (update_loop(), notify_loop(app)):
        task = asyncio.ensure_future(coroutine)
        _background.add(task)
        task.add_done_callback(_background.discard)
    if first_start:
        await open_toolbelt(connection, hide_profiles=tools_never_picked)


if __name__ == "__main__":
    import iterm2
    iterm2.run_forever(main)
