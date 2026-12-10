import asyncio
import contextlib
import io
import json
import os
import re
import signal
import string
import subprocess
import sys
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest import mock

# the tests must not read the config of the machine they run on. A file that does not exist gives the defaults and
# never changes; /dev/null changes whenever something writes to it, and live() would then reload the module and drop
# what a test patched
os.environ["CLAUDE_SIDEBAR_CONFIG"] = os.path.join(tempfile.gettempdir(), f"claude-sidebar-tests-{os.getpid()}",
                                                   "config.toml")

import claude_sidebar  # noqa: E402
from claude_sidebar import (STRINGS, T, board_sessions, board_state, check_request, claude_step, codex_step,  # noqa: E402
                            codex_task, describe_tool, due_notifications, find_rollouts, first_prompt, focused_session, is_board, is_codex,
                            last_prompt, listening_ports, load_config, notification_text, page, pending_alerts, port_owners, pr_label,
                            processes, prompted_at, prune_caches, read_head, read_request, read_tail, session_name,
                            strip_token, subagents)

HERE = os.path.dirname(os.path.abspath(__file__))


def line(entry):
    return json.dumps(entry)


def fresh_caches():
    stack = contextlib.ExitStack()
    for name in ("_cache", "_heads", "_transcripts", "_rollouts", "_prs", "_prompts"):
        stack.enter_context(mock.patch.dict(getattr(claude_sidebar, name), clear=True))
    stack.enter_context(mock.patch.object(claude_sidebar, "_touched", set()))
    stack.enter_context(mock.patch.dict(claude_sidebar._pruned, at=0))
    return stack


def canned(output, calls=None):
    async def fake_run(*args, **kwargs):
        if calls is not None:
            calls.append(args)
        return output(args) if callable(output) else output
    return fake_run


def write_config(folder, text):
    path = os.path.join(folder, "config.toml")
    with open(path, "w") as f:
        f.write(text)
    return path


def fake_iterm2(checked, broken=None, disabled=None):
    """An iterm2 module whose main menu has the items of `checked` (identifier -> ticked). An item of `disabled`
    stays disabled, as with no window open, for that many queries; the item `broken` fails. It records the items
    read and selected and the tools registered."""
    log = {"asked": [], "selected": [], "registered": []}
    disabled = dict(disabled or {})

    class MainMenu:
        @staticmethod
        async def async_get_menu_item_state(connection, identifier):
            log["asked"].append(identifier)
            if identifier == broken:
                raise RuntimeError("BAD_IDENTIFIER")
            enabled = disabled.get(identifier, 0) <= 0
            disabled[identifier] = disabled.get(identifier, 0) - 1
            return SimpleNamespace(checked=checked[identifier], enabled=enabled)

        @staticmethod
        async def async_select_menu_item(connection, identifier):
            if disabled.get(identifier, 0) >= 0:
                raise RuntimeError("DISABLED")
            log["selected"].append(identifier)
            checked[identifier] = not checked[identifier]

    async def get_app(connection):
        return "app"

    async def register(connection, name, identifier, reveal, url):
        log["registered"].append((name, identifier))

    return SimpleNamespace(MainMenu=MainMenu, async_get_app=get_app,
                           tool=SimpleNamespace(async_register_web_view_tool=register)), log


def start(settings, checked, broken=None, disabled=None, wait=60, after=None):
    """Runs main() against a fake iTerm2 whose settings come from `settings` (key -> `defaults read` text, None when
    it cannot be read), then the coroutine function `after` in the same loop; returns the log and what the script
    printed."""
    module, log = fake_iterm2(checked, broken, disabled)

    async def serve(app, token):
        return None

    async def setting(key):
        return settings.get(key, "")

    async def update_loop():  # runs until the script stops, as the real one
        log["update_loop"] = True
        await asyncio.Event().wait()

    async def notify_loop(app):
        await asyncio.Event().wait()
    out = io.StringIO()
    with mock.patch.dict(sys.modules, iterm2=module), mock.patch.object(claude_sidebar, "serve", serve), \
            mock.patch.object(claude_sidebar, "iterm_setting", setting), \
            mock.patch.object(claude_sidebar, "update_loop", update_loop), \
            mock.patch.object(claude_sidebar, "notify_loop", notify_loop), \
            mock.patch.multiple(claude_sidebar, WINDOW_WAIT=wait, WINDOW_POLL=0), contextlib.redirect_stdout(out):
        async def run():
            await claude_sidebar.main("connection")
            if after:
                await after()
        asyncio.run(run())
    return log, out.getvalue()


def update_sandbox(folder, **config):
    """Keeps the update state and log in folder, and starts from a clean in-memory state and the given config."""
    stack = contextlib.ExitStack()
    stack.enter_context(mock.patch.multiple(claude_sidebar, UPDATES_PATH=os.path.join(folder, "updates.json"),
                                            UPDATE_LOG=os.path.join(folder, "update.log")))
    stack.enter_context(mock.patch.dict(claude_sidebar._updates, due=0, latest="", installing="", failed="", notice="",
                                        restarting=False))
    stack.enter_context(mock.patch.dict(claude_sidebar.CONFIG, updates=config.get("updates", ""), updates_invalid=False,
                                        error=""))
    return stack


class SidebarTest(unittest.TestCase):
    def test_snapshot_returns_the_error_instead_of_failing(self):
        async def broken(app):
            return {}["pid"]
        with mock.patch.object(claude_sidebar, "collect", broken):
            result = asyncio.run(claude_sidebar.snapshot(None))
        self.assertIn("KeyError: 'pid'", result["error"])
        self.assertIn("broken", result["error"])

    def test_first_prompt_skips_meta_and_tagged_text(self):
        lines = [
            line({"type": "user", "isMeta": True, "message": {"content": "meta"}}),
            line({"type": "user", "message": {"content": [
                {"type": "text", "text": "<system-reminder>x</system-reminder>"},
                {"type": "text", "text": "can you explain\n what this does?"}]}}),
        ]
        self.assertEqual(first_prompt(lines), "can you explain what this does?")

    def test_claude_step_shows_pending_tool_and_thinking(self):
        use = {"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Bash", "input": {"command": "make test", "description": "Run the tests"}}]}}
        result = {"type": "user", "message": {"content": [{"type": "tool_result"}]}}
        self.assertEqual(claude_step([use, {"type": "attachment"}]), "Bash: Run the tests")
        self.assertEqual(claude_step([use, result]), T["thinking"])
        self.assertEqual(describe_tool("mcp__plugin_playwright_playwright__browser_click", {}), "browser_click")

    def test_codex_task_and_step(self):
        entries = [
            {"payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "# AGENTS.md x"}]}},
            {"payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "\n## Fix the test\nmore"}]}},
            {"payload": {"type": "custom_tool_call", "call_id": "a", "input": 'tools.exec_command({cmd:"ls -la"})'}},
            {"payload": {"type": "custom_tool_call_output", "call_id": "a"}},
            {"payload": {"type": "custom_tool_call", "call_id": "b", "input": 'tools.exec_command({cmd:"make  check"})'}},
        ]
        running = T["command"].format(cmd="make check")
        self.assertEqual(codex_task(entries), "Fix the test")
        self.assertEqual(codex_step(entries), running)
        self.assertEqual(codex_step(entries + [{"payload": {"type": "task_complete"}}]), T["finished"])
        polling = entries + [
            {"payload": {"type": "custom_tool_call_output", "call_id": "b"}},
            {"payload": {"type": "custom_tool_call", "call_id": "c", "input": "tools.write_stdin({session_id:1})"}},
        ]
        self.assertEqual(codex_step(polling), running)

    def test_session_name_drops_state_and_defaults(self):
        self.assertEqual(session_name("🙋 ABC-1 · repo-1", "Default", "repo-1"), "ABC-1 · repo-1")
        self.assertEqual(session_name("⏳ main · project-a", "Default", "project-a"), "main · project-a")
        self.assertEqual(session_name("repo-2 · ABC-2 — Fix", "Default", "repo-2"), "repo-2 · ABC-2 — Fix")
        self.assertEqual(session_name("🙋 project-b", "Default", "project-b"), "")
        self.assertEqual(session_name("Default", "Default", "project-b"), "")
        self.assertEqual(session_name(None, "Default", "project-b"), "")

    def test_is_codex_matches_the_cli_not_its_callers(self):
        self.assertTrue(is_codex("node /opt/homebrew/bin/codex exec -C /x -m gpt"))
        self.assertFalse(is_codex("/bin/zsh -c cd /x && codex exec -m gpt"))
        self.assertFalse(is_codex("bash /opt/scripts/codex-wrapper.sh --dir /x"))

    def test_alerts_are_dropped_after_the_user_types_and_kept_after_a_task_notification(self):
        typed = {"type": "user", "origin": {"kind": "human"}, "timestamp": "2026-11-18T10:00:00.000Z",
                 "message": {"content": "done"}}
        task = {"type": "user", "origin": {"kind": "task-notification"}, "timestamp": "2026-11-18T10:05:00.000Z",
                "message": {"content": "<task-notification>x</task-notification>"}}
        bang = {"type": "user", "timestamp": "2026-11-18T10:07:00.000Z",
                "message": {"content": "<bash-input>make</bash-input>"}}
        ten = prompted_at([typed])
        self.assertEqual(prompted_at([typed, task]), ten)
        self.assertEqual(prompted_at([typed, task, bang]), ten + 420)
        self.assertEqual(prompted_at([task]), 0)
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(claude_sidebar.CONFIG, alerts_dir=folder):
            path = os.path.join(folder, "S1.jsonl")
            with open(path, "w") as f:
                f.write("\n".join([json.dumps({"at": ten - 60, "text": "old"}), json.dumps({"at": ten + 60, "text": "new"}),
                                   json.dumps({"at": "soon", "text": "bad"}), "[]"]) + "\n")
            self.assertEqual([a["text"] for a in pending_alerts("S1", ten)], ["new"])
            self.assertEqual(pending_alerts("S1", ten + 120), [])
            self.assertFalse(os.path.exists(path))

    def test_ports_are_those_of_processes_below_each_claude_and_not_claude_own(self):
        table = {1144: (1128, "ttys003", 0, "claude"), 77874: (1144, "??", 0, "zsh"), 77915: (77874, "??", 0, "node astro"),
                 20256: (1, "ttys005", 0, "claude"), 4016: (1, "??", 0, "python proxy")}
        owner = port_owners(table, [1144, 20256])
        self.assertEqual(owner, {77874: 1144, 77915: 1144})
        lsof = "p1144\nf22\nn127.0.0.1:56924\np77915\nf32\nn[::1]:4322\nf33\nn*:4321\np4016\nf13\nn127.0.0.1:4001\n"
        self.assertEqual(listening_ports(lsof, owner), {1144: [4321, 4322]})

    def test_pr_label_marks_drafts_and_skips_missing_prs(self):
        self.assertEqual(pr_label({"number": 12, "state": "OPEN", "isDraft": True}), {"number": 12, "state": "draft"})
        self.assertEqual(pr_label({"number": 12, "state": "MERGED", "isDraft": False}), {"number": 12, "state": "merged"})
        self.assertIsNone(pr_label(None))

    def test_stage_and_checkout_come_from_the_board_when_it_knows_them(self):
        state = {"agents": [{"sid": "a", "stage": 2, "where": "repo-1"}, {"sid": "b", "stage": 1, "where": "repo-2"},
                            {"sid": "c", "stage": -1, "where": ""}, {"stage": 2, "where": "repo-1"}]}
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "repo-1", ".git"))
            board = {"checkout_root": root, "stages": ["Plan", "Code", "Review"]}
            self.assertEqual(board_sessions(state, board), {"a": ("Review", os.path.join(root, "repo-1")),
                                                            "b": ("Code", ""), "c": ("", "")})
        pattern = re.compile(r"(^|[\s/])board\.py(\s|$)")
        self.assertTrue(is_board("/x/Python -B /x/Board.app/Contents/Resources/board/board.py --port 0", pattern))
        self.assertTrue(is_board("python3 board.py --port 8788", pattern))
        self.assertFalse(is_board("python3 /x/board/test_board.py", pattern))

    def test_focused_session_is_the_current_tab_only_while_iterm_is_in_front(self):
        tab = SimpleNamespace(current_session=SimpleNamespace(session_id="S1"))
        app = SimpleNamespace(app_active=True, current_terminal_window=SimpleNamespace(current_tab=tab))
        self.assertEqual(focused_session(app), "S1")
        app.app_active = False
        self.assertIsNone(focused_session(app))

    def test_config_defaults_when_the_file_is_missing_and_the_example_file_loads(self):
        with tempfile.TemporaryDirectory() as folder:
            config = load_config(os.path.join(folder, "missing.toml"))
        home = os.path.expanduser("~")
        self.assertEqual(config["language"], "en")
        self.assertEqual(config["port"], 47321)
        self.assertEqual(config["accounts"], [(STRINGS["en"]["default_account"], os.path.join(home, ".claude"))])
        self.assertEqual(config["alerts_dir"], os.path.join(home, ".cache/claude-sidebar/alerts"))
        self.assertEqual(config["statusline_dir"], os.path.join(home, ".cache/claude-sidebar/statusline"))
        self.assertIsNone(config["board"])
        self.assertEqual(config["error"], "")
        self.assertEqual(load_config(os.path.join(HERE, "config.example.toml"))["error"], "")

    def test_config_overrides_and_unknown_language_and_broken_file(self):
        with tempfile.TemporaryDirectory() as folder:
            config = load_config(write_config(folder, """
language = "de"
port = 5000
gh = "/opt/gh"
alerts_dir = "/tmp/alerts"
[[accounts]]
label = "personal"
config_dir = "~/.claude"
[[accounts]]
config_dir = "/x/.claude-work"
[board]
process = '(^|[\\s/])board\\.py(\\s|$)'
checkout_root = "/x/checkouts"
stages = ["Plan", "Code"]
"""))
            self.assertEqual(config["language"], "de")
            self.assertEqual(config["port"], 5000)
            self.assertEqual(config["gh"], "/opt/gh")
            self.assertEqual(config["alerts_dir"], "/tmp/alerts")
            self.assertEqual(config["accounts"], [("personal", os.path.expanduser("~/.claude")),
                                                  (".claude-work", "/x/.claude-work")])
            self.assertEqual(config["board"]["stages"], ["Plan", "Code"])
            self.assertEqual(config["board"]["path"], "/state.json")
            self.assertTrue(is_board("python3 board.py", config["board"]["process"]))
            self.assertEqual(load_config(write_config(folder, 'language = "xx"\n[board]\nstages = ["A"]\n'))["language"], "en")
            self.assertIsNone(load_config(write_config(folder, '[board]\nstages = ["A"]\n'))["board"])
            self.assertEqual(config["updates"], "")
            self.assertEqual(load_config(write_config(folder, 'updates = "notify"\n'))["updates"], "notify")
            wrong = load_config(write_config(folder, 'updates = "weekly"\n'))
            self.assertEqual((wrong["error"], wrong["updates"], wrong["updates_invalid"]), ("", "off", True))
            self.assertEqual((config["notifications"], config["notifications_invalid"]), (True, False))
            self.assertFalse(load_config(write_config(folder, "notifications = false\n"))["notifications"])
            wrong = load_config(write_config(folder, 'notifications = "yes"\n'))
            self.assertEqual((wrong["error"], wrong["notifications"], wrong["notifications_invalid"]), ("", False, True))
            broken = load_config(write_config(folder, "language = \n"))
            self.assertTrue(broken["error"].startswith(os.path.join(folder, "config.toml")), broken["error"])
            self.assertEqual(broken["language"], "en")

    def test_notifications_fire_once_on_waiting_and_on_newer_alerts_and_skip_the_focused_session(self):
        state = {"status": {}, "started": 100}
        reason = T["notify_waiting"]
        clock = iter(range(1000, 2000, 5))

        def step(sessions, alerts=None, focused=None):
            return due_notifications(state, sessions, alerts or {}, focused, next(clock))
        # first seen already waiting: not news
        self.assertEqual(step([("C1", "S1", "waiting")]), [])
        self.assertEqual(step([("C1", "S1", "busy")]), [])
        # held for one round, then once
        self.assertEqual(step([("C1", "S1", "waiting")]), [])
        self.assertEqual(step([("C1", "S1", "waiting")]), [("S1", reason)])
        self.assertEqual(step([("C1", "S1", "waiting")]), [])
        # a session in the focused tab is marked as handled: it does not fire later either
        step([("C2", "S2", "busy")], focused="S2")
        self.assertEqual(step([("C2", "S2", "waiting")], focused="S2"), [])
        self.assertEqual(step([("C2", "S2", "waiting")]), [])
        # one that answers before the round that would post it does not notify
        step([("C3", "S3", "busy")])
        step([("C3", "S3", "waiting")])
        self.assertEqual(step([("C3", "S3", "busy")]), [])
        self.assertEqual(step([("C3", "S3", "busy")]), [])
        # alerts: older than the start or than the last one notified are skipped
        old, new = {"at": 90, "text": "old"}, {"at": 150, "text": "new"}
        self.assertEqual(step([], {"S4": [old]}), [])
        self.assertEqual(step([], {"S4": [old, new]}), [("S4", "new")])
        self.assertEqual(step([], {"S4": [old, new]}), [])
        self.assertEqual(step([], {"S4": [new, {"at": 151, "text": "next"}]}), [("S4", "next")])
        self.assertEqual(step([], {"S5": [new]}, focused="S5"), [])
        self.assertEqual(step([], {"S5": [new]}), [])
        # a second alert with the same second, and a future or millisecond one, do not silence the session
        self.assertEqual(step([], {"S6": [{"at": 500, "text": "A"}]}), [("S6", "A")])
        self.assertEqual(step([], {"S6": [{"at": 500, "text": "A"}, {"at": 500, "text": "B"}]}), [("S6", "B")])
        self.assertEqual(step([], {"S6": [{"at": 10 ** 12, "text": "ms"}, {"at": 501, "text": "C"}]}),
                         [("S6", "C"), ("S6", "ms")])
        self.assertEqual(step([], {"S6": [{"at": 502, "text": "D"}]}), [("S6", "D")])

    def test_a_hook_alert_and_a_change_to_waiting_for_one_event_give_one_notification(self):
        for name, alert_round in (("before", 0), ("same round", 1), ("next round", 2)):
            state = {"status": {}, "started": 100}
            clock = iter(range(1000, 2000, 5))
            alert = {"at": 200 + alert_round, "text": "needs you"}
            sent = []
            for i, status in enumerate(("busy", "busy", "waiting", "waiting", "waiting")):
                # the transition is seen in round 2; the alert comes in round 1, 2 or 3
                found = {"S1": [alert]} if i == alert_round + 1 else {}
                sent += due_notifications(state, [("C1", "S1", status)], found, None, next(clock))
            self.assertEqual(sent, [("S1", "needs you")], name)
        # an alert long before the change does not hide it
        state = {"status": {}, "started": 100}
        sent = []
        for now, status, found in ((1000, "busy", {"S1": [{"at": 200, "text": "old news"}]}), (1030, "busy", {}),
                                   (1035, "waiting", {}), (1040, "waiting", {})):
            sent += due_notifications(state, [("C1", "S1", status)], found, None, now)
        self.assertEqual(sent, [("S1", "old news"), ("S1", T["notify_waiting"])])
        # a blank alert posts nothing, so it must not cancel the waiting notification
        state = {"status": {}, "started": 100}
        got = [due_notifications(state, [("C1", "S1", status)], found, None, now) for now, status, found in (
            (1000, "busy", {}), (1005, "waiting", {"S1": [{"at": 1004, "text": ""}]}), (1010, "waiting", {}),
            (1015, "waiting", {}))]
        self.assertEqual(got, [[], [], [("S1", T["notify_waiting"])], []])
        # nor does an alert seen in the tab you were looking at, once you left it
        state = {"status": {}, "started": 100}
        got = [due_notifications(state, [("C1", "S1", status)], found, focus, now) for now, status, found, focus in (
            (1000, "busy", {}, None), (1005, "waiting", {"S1": [{"at": 1004, "text": "x"}]}, "S1"), (1010, "waiting", {}, None),
            (1015, "waiting", {}, None))]
        self.assertEqual(got, [[], [], [], []])
        state = {"status": {}, "started": 100}
        got = [due_notifications(state, [("C1", "S1", status)], found, focus, now) for now, status, found, focus in (
            (1000, "busy", {}, "S1"), (1005, "busy", {"S1": [{"at": 1004, "text": "x"}]}, "S1"), (1010, "waiting", {}, None),
            (1015, "waiting", {}, None))]
        self.assertEqual(got, [[], [], [], [("S1", T["notify_waiting"])]])
        # one failed listing does not lose the change to waiting, but a session gone for a minute is forgotten
        state = {"status": {}, "started": 100}
        got = [due_notifications(state, sessions, {}, None, now) for now, sessions in (
            (1000, [("C1", "S1", "busy")]), (1005, []), (1010, [("C1", "S1", "waiting")]), (1015, [("C1", "S1", "waiting")]))]
        self.assertEqual(got, [[], [], [], [("S1", T["notify_waiting"])]])
        state = {"status": {}, "started": 100}
        got = [due_notifications(state, sessions, {}, None, now) for now, sessions in (
            (1000, [("C1", "S1", "busy")]), (1005, [("C1", "S1", "waiting")]), (1010, []), (1015, [("C1", "S1", "waiting")]))]
        self.assertEqual(got, [[], [], [], [("S1", T["notify_waiting"])]])
        state = {"status": {}, "started": 100}
        got = [due_notifications(state, sessions, {}, None, now) for now, sessions in (
            (1000, [("C1", "S1", "busy")]), (1100, []), (1105, [("C1", "S1", "waiting")]), (1110, [("C1", "S1", "waiting")]))]
        self.assertEqual(got, [[], [], [], []])

    def test_notification_text_has_no_controls_and_is_capped(self):
        text = notification_text("api\x1b]52;c;AAAA\x07", "a\x00b\x7fc\x9bd\x9d\ne")
        self.assertEqual(text, "api ]52;c;AAAA — a b c d e")
        self.assertIsNone(re.search("[\x00-\x1f\x7f-\x9f]", text))
        long = notification_text("name", "x" * 500)
        self.assertEqual((len(long), long[-1]), (claude_sidebar.NOTIFY_MAX, "…"))
        # a long name never pushes the reason out
        text = notification_text("p" * 184, T["notify_waiting"])
        self.assertTrue(text.endswith(f"… — {T['notify_waiting']}"), text)
        self.assertLessEqual(len(text), claude_sidebar.NOTIFY_MAX)

    def test_a_session_that_leaves_the_windows_for_a_round_does_not_repost_its_old_alerts(self):
        sent = []

        class Session:
            session_id = "S1"

            async def async_get_variable(self, name):
                return {"tty": "/dev/ttys001", "autoName": "tab", "profileName": "Default"}[name]

            async def async_inject(self, data):
                sent.append(data)
        session, windows = Session(), []
        app = SimpleNamespace(app_active=False, current_terminal_window=None, terminal_windows=windows,
                              get_session_by_id=lambda i: session if i == "S1" else None)

        async def listing(config_dir):
            return []

        async def table():
            return {}
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.dict(claude_sidebar.CONFIG, alerts_dir=folder, notifications=True, error=""), \
                mock.patch.object(claude_sidebar, "list_sessions", listing), mock.patch.object(claude_sidebar, "processes", table), \
                mock.patch.dict(claude_sidebar._notified, clear=True):
            claude_sidebar._notified.update(status={}, started=100)
            with open(os.path.join(folder, "S1.jsonl"), "w") as f:
                f.write(line({"at": 200, "text": "A"}) + "\n")

            def round():
                asyncio.run(claude_sidebar.notify_round(app))
            windows[:] = [SimpleNamespace(tabs=[SimpleNamespace(sessions=[session])])]
            round()
            windows[:] = []
            round()
            windows[:] = [SimpleNamespace(tabs=[SimpleNamespace(sessions=[session])])]
            round()
            self.assertEqual(len(sent), 1)
            # once its file is gone the record goes too
            os.remove(os.path.join(folder, "S1.jsonl"))
            round()
            self.assertNotIn("S1", claude_sidebar._notified["handled"])

    def test_every_language_has_the_same_keys_and_placeholders(self):
        def fields(text):
            return {name for _, name, _, _ in string.Formatter().parse(text) if name}
        for language, table in STRINGS.items():
            self.assertEqual(table.keys(), STRINGS["en"].keys(), language)
            for key, text in table.items():
                self.assertEqual(fields(text), fields(STRINGS["en"][key]), (language, key))
            html = page(language).decode()
            self.assertIn(f'<html lang="{language}">', html)
            self.assertNotIn("__STRINGS__", html)

    def test_request_check_refuses_foreign_hosts_and_cross_site_activation(self):
        ok = {"host": "127.0.0.1:47321"}
        page_post = {"host": "localhost:47321", "origin": "http://localhost:47321", "x-claude-sidebar": "1"}
        self.assertEqual(check_request("GET", "/api", ok, 47321), "")
        self.assertEqual(check_request("GET", "/", {"host": "localhost:47321"}, 47321), "")
        self.assertEqual(check_request("GET", "/api", {"host": "attacker.example:47321"}, 47321), "403 Forbidden")
        self.assertEqual(check_request("GET", "/api", {}, 47321), "403 Forbidden")
        self.assertEqual(check_request("GET", "/api", {"host": "127.0.0.1:1"}, 47321), "403 Forbidden")
        self.assertEqual(check_request("POST", "/activate/S1", page_post, 47321), "")
        self.assertEqual(check_request("POST", "/activate/S1", dict(ok, **{"x-claude-sidebar": "1"}), 47321), "")
        self.assertEqual(check_request("GET", "/activate/S1", page_post, 47321), "405 Method Not Allowed")
        self.assertEqual(check_request("POST", "/activate/S1", dict(page_post, origin="https://attacker.example"), 47321),
                         "403 Forbidden")
        self.assertEqual(check_request("POST", "/activate/S1", dict(page_post, origin="null"), 47321), "403 Forbidden")
        self.assertEqual(check_request("POST", "/activate/S1", {"host": "127.0.0.1:47321",
                                                                "origin": "http://127.0.0.1:47321"}, 47321),
                         "403 Forbidden")
        self.assertEqual(check_request("POST", "/updates/auto", page_post, 47321), "")
        self.assertEqual(check_request("GET", "/updates/auto", page_post, 47321), "405 Method Not Allowed")
        self.assertEqual(check_request("POST", "/updates/auto", ok, 47321), "403 Forbidden")


    def test_request_check_needs_the_token_as_the_first_path_segment(self):
        ok = {"host": "127.0.0.1:47321"}
        page_post = {"host": "localhost:47321", "origin": "http://localhost:47321", "x-claude-sidebar": "1"}
        token = "s3cret-Token_1"
        self.assertEqual(check_request("GET", f"/{token}/", ok, 47321, token), "")
        self.assertEqual(check_request("GET", f"/{token}/api", ok, 47321, token), "")
        for path in ("/", "/api", f"/{token}", f"/{token[:-1]}/api", f"/x/{token}/api"):
            self.assertEqual(check_request("GET", path, ok, 47321, token), "404 Not Found", path)
        self.assertEqual(check_request("GET", f"/{token}/activate/S1", page_post, 47321, token), "405 Method Not Allowed")
        self.assertEqual(check_request("POST", f"/{token}/activate/S1", page_post, 47321, token), "")
        self.assertEqual(check_request("GET", f"/{token}/api", {"host": "attacker.example:47321"}, 47321, token),
                         "403 Forbidden")
        self.assertEqual(strip_token(f"/{token}/activate/S1", token), "/activate/S1")

    def test_read_request_parses_the_head_and_gives_up_after_too_many_headers(self):
        async def read(data):
            reader = asyncio.StreamReader()
            reader.feed_data(data)
            reader.feed_eof()
            return await read_request(reader)
        self.assertEqual(asyncio.run(read(b"GET /t/api HTTP/1.1\r\nHost: 127.0.0.1:1\r\n\r\n")),
                         ("GET", "/t/api", {"host": "127.0.0.1:1"}))
        self.assertIsNone(asyncio.run(read(b"GET / HTTP/1.1\r\n" + b"X-A: 1\r\n" * 101 + b"\r\n")))

    def test_run_gives_up_on_a_command_that_hangs(self):
        async def hung():
            out = await claude_sidebar.run("/bin/sleep", "5", timeout=0.2)
            await asyncio.sleep(0.1)
            return out
        started = time.monotonic()
        self.assertEqual(asyncio.run(hung()), "")
        self.assertLess(time.monotonic() - started, 3)

    def test_processes_read_the_start_time_and_the_whole_command(self):
        out = ("  101     1 ttys003  Mon Dec  7 09:15:02 2026     /bin/zsh -l\n"
               "  202   101 ??       Mon Dec  7 09:16:00 2026     node /x/codex exec -m model  --cd /x\n"
               "  303\n")
        with mock.patch.object(claude_sidebar, "run", canned(out)):
            table = asyncio.run(processes())
        self.assertEqual(sorted(table), [101, 202])
        self.assertEqual(table[202], (101, "??", time.mktime((2026, 12, 7, 9, 16, 0, 0, 0, -1)),
                                      "node /x/codex exec -m model  --cd /x"))
        self.assertEqual(table[101][1], "ttys003")

    def test_find_rollouts_keeps_the_oldest_rollout_of_each_tree_and_asks_again_while_none_is_open(self):
        table = {10: (1, "??", 0, "codex exec"), 11: (10, "??", 0, "codex"), 12: (11, "??", 0, "codex"),
                 20: (1, "??", 0, "codex exec")}
        folder = "/home/u/.codex/sessions/2026/12/07/"
        lsof = (f"p11\nf20\nn{folder}rollout-2026-12-07T10-05-00-b.jsonl\n"
                f"p12\nf21\nn{folder}rollout-2026-12-07T10-00-00-a.jsonl\nf22\nn/home/u/.codex/log/codex.log\n")
        calls = []
        with fresh_caches(), mock.patch.object(claude_sidebar, "run", canned(lambda a: "" if calls[1:] else lsof, calls)):
            self.assertEqual(asyncio.run(find_rollouts(table, [(10, 0), (20, 0)])),
                             {10: folder + "rollout-2026-12-07T10-00-00-a.jsonl"})
            self.assertTrue({"-n", "-P"} <= set(calls[0]))
            self.assertEqual(sorted(calls[0][calls[0].index("-p") + 1].split(",")), ["10", "11", "12", "20"])
            asyncio.run(find_rollouts(table, [(10, 0), (20, 0)]))
            self.assertEqual(calls[1][calls[1].index("-p") + 1], "20")
            del table[10]
            self.assertEqual(asyncio.run(find_rollouts(table, [(20, 0)])), {})

    def test_read_tail_drops_the_cut_first_line_only_when_the_file_is_longer_than_the_tail(self):
        with tempfile.TemporaryDirectory() as folder, fresh_caches(), mock.patch.object(claude_sidebar, "TAIL_BYTES", 18):
            cut, whole = os.path.join(folder, "cut.jsonl"), os.path.join(folder, "whole.jsonl")
            with open(cut, "w") as f:
                f.write('x{"n": 0}\n{"n": 1}\n')
            with open(whole, "w") as f:
                f.write('{"n": 0}\n{"n": 1}\n')
            self.assertEqual(read_tail(cut)[0], [{"n": 1}])
            self.assertEqual(read_tail(whole)[0], [{"n": 0}, {"n": 1}])

    def test_alerts_skip_infinite_times_and_the_file_stays_when_a_hook_appends_while_it_is_read(self):
        real_parse = claude_sidebar.parse
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(claude_sidebar.CONFIG, alerts_dir=folder):
            path = os.path.join(folder, "S1.jsonl")
            with open(path, "w") as f:
                f.write('{"at": Infinity, "text": "inf"}\n{"at": 1e400, "text": "big"}\n{"at": NaN, "text": "nan"}\n')

            def appending(lines):
                with open(path, "a") as f:
                    f.write(json.dumps({"at": 200, "text": "late"}) + "\n")
                return real_parse(lines)
            with mock.patch.object(claude_sidebar, "parse", appending):
                self.assertEqual(pending_alerts("S1", 100), [])
            self.assertEqual([a["text"] for a in pending_alerts("S1", 100)], ["late"])

    def test_read_head_caches_only_once_there_is_a_result(self):
        def task(lines):
            return codex_task(claude_sidebar.parse(lines))
        prompt = {"payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "Fix it"}]}}
        with tempfile.TemporaryDirectory() as folder, fresh_caches():
            path = os.path.join(folder, "rollout.jsonl")
            with open(path, "w") as f:
                f.write(line({"payload": {"type": "session_meta"}}) + "\n")
            self.assertEqual(read_head(path, task), "")
            with open(path, "a") as f:
                f.write(line(prompt) + "\n")
            self.assertEqual(read_head(path, task), "Fix it")

    def test_codex_step_follows_a_new_task_and_reads_argv_and_escaped_commands(self):
        def call(call_id, arguments):
            return {"payload": {"type": "function_call", "name": "exec_command", "call_id": call_id,
                                "arguments": json.dumps(arguments)}}
        started = [call("a", {"cmd": "ls"}), {"payload": {"type": "function_call_output", "call_id": "a"}},
                   {"payload": {"type": "task_complete"}}, {"payload": {"type": "task_started"}}]
        self.assertEqual(codex_step(started), T["thinking"])
        self.assertEqual(codex_step(started + [call("b", {"command": ["bash", "-lc", "make  check"]})]),
                         T["command"].format(cmd="make check"))
        self.assertEqual(codex_step([call("c", {"cmd": 'echo "hi"'})]), T["command"].format(cmd='echo "hi"'))

    def test_last_prompt_never_moves_back_when_the_prompt_leaves_the_tail(self):
        typed = {"type": "user", "origin": {"kind": "human"}, "timestamp": "2026-11-18T10:00:00.000Z",
                 "message": {"content": "go"}}
        with fresh_caches():
            first = last_prompt("S1", [typed])
            self.assertEqual(last_prompt("S1", []), first)
            self.assertEqual(last_prompt("S1", [dict(typed, timestamp="2026-11-18T10:01:00.000Z")]), first + 60)
            self.assertEqual(last_prompt("S2", []), 0)

    def test_subagents_skip_broken_meta_files(self):
        with tempfile.TemporaryDirectory() as folder, fresh_caches():
            agents = os.path.join(folder, "session", "subagents")
            os.makedirs(agents)
            metas = {"empty": "", "list": "[]", "nolog": "{}", "done": '{"finished": true}',
                     "ok": '{"description": "Check the logs"}'}
            for name, meta in metas.items():
                with open(os.path.join(agents, name + ".meta.json"), "w") as f:
                    f.write(meta)
                if name != "nolog":
                    open(os.path.join(agents, name + ".jsonl"), "w").close()
            found = subagents(os.path.join(folder, "session.jsonl"), time.time())
        self.assertEqual([a["title"] for a in found], ["Check the logs"])

    def test_prune_caches_drops_the_entries_no_snapshot_used_since_the_last_prune(self):
        with fresh_caches():
            claude_sidebar._cache.update(a=1, b=2)
            claude_sidebar._touched.add("a")
            prune_caches(claude_sidebar.PRUNE_EVERY - 1)
            self.assertEqual(sorted(claude_sidebar._cache), ["a", "b"])
            prune_caches(claude_sidebar.PRUNE_EVERY)
            self.assertEqual(sorted(claude_sidebar._cache), ["a"])
            prune_caches(2 * claude_sidebar.PRUNE_EVERY)
            self.assertEqual(claude_sidebar._cache, {})

    def test_board_port_moves_to_the_next_one_when_the_answer_is_not_the_board_json(self):
        board = {"url": "", "process": re.compile("board"), "path": "/state.json", "stages": ["Plan"],
                 "checkout_root": "/x"}

        def answer(args):
            if args[0].endswith("lsof"):
                return "p5\nf3\nn127.0.0.1:8001\nf4\nn127.0.0.1:8002\n"
            return '{"agents": [{"sid": "a", "stage": 0}]}' if ":8002/" in args[-1] else "<html>"
        calls, table = [], {5: (1, "??", 0, "python3 board.py")}
        with mock.patch.dict(claude_sidebar.CONFIG, board=board), mock.patch.object(claude_sidebar, "run", canned(answer, calls)), \
                mock.patch.dict(claude_sidebar._board, at=0, pid=None, port=None, failed=0, sessions={}):
            self.assertEqual(asyncio.run(board_state(table, 100)), {})
            self.assertEqual(asyncio.run(board_state(table, 200)), {"a": ("Plan", "")})
        self.assertEqual([c[-1] for c in calls if "curl" in c[0]],
                         ["http://127.0.0.1:8001/state.json", "http://127.0.0.1:8002/state.json"])

    def test_live_reports_a_broken_reload_and_waits_for_the_next_change(self):
        reloads = []

        def broken(module):
            reloads.append(module)
            raise SyntaxError("bad")
        with mock.patch.dict(claude_sidebar._reload, tried="", error=""), \
                mock.patch.object(claude_sidebar, "version", lambda: "changed"), \
                mock.patch.object(claude_sidebar.importlib, "reload", broken):
            self.assertIs(claude_sidebar.live(), claude_sidebar)
            self.assertIs(claude_sidebar.live(), claude_sidebar)
            self.assertEqual(asyncio.run(claude_sidebar.snapshot(None)), {"error": "SyntaxError: bad"})
        self.assertEqual(len(reloads), 1)


    def test_first_start_opens_the_toolbelt_without_the_default_profiles_tool(self):
        log, _ = start({}, {"Toolbelt.Profiles": True, "Show Toolbelt": False})
        self.assertEqual(log["registered"], [("Claude", claude_sidebar.TOOL_ID)])
        self.assertEqual(log["selected"], ["Toolbelt.Profiles", "Show Toolbelt"])
        self.assertTrue(log["update_loop"])

    def test_first_start_keeps_the_tools_the_user_picked_and_an_open_toolbelt(self):
        log, _ = start({"ToolbeltTools": "(\n    Profiles\n)"}, {"Toolbelt.Profiles": True, "Show Toolbelt": True})
        self.assertEqual(log["asked"], ["Show Toolbelt"])
        self.assertEqual(log["selected"], [])

    def test_later_starts_and_unreadable_settings_leave_the_toolbelt_alone(self):
        url = 'URL = "http://127.0.0.1:47321/x/";'
        for registry in (f'{{\n    "io.github.filnik.claude-sidebar" =     {{\n        {url}\n    }};\n}}',
                         f'{{\n    io.github.filnik.claude-sidebar = {{ {url} }};\n}}', None):
            log, _ = start({"NoSyncDynamicTools": registry}, {})
            self.assertEqual(log["registered"], [("Claude", claude_sidebar.TOOL_ID)])
            self.assertEqual(log["asked"], [])
        log, _ = start({"NoSyncDynamicTools": f'{{\n    "io.github.filnik.claude-sidebar.dev" = {{ {url} }};\n}}'},
                       {"Toolbelt.Profiles": False, "Show Toolbelt": False})
        self.assertEqual(log["selected"], ["Show Toolbelt"])

    def test_first_start_waits_for_a_window_and_says_when_none_came(self):
        log, _ = start({}, {"Toolbelt.Profiles": False, "Show Toolbelt": False}, disabled={"Show Toolbelt": 2})
        self.assertEqual(log["asked"], ["Toolbelt.Profiles"] + ["Show Toolbelt"] * 4)
        self.assertEqual(log["selected"], ["Show Toolbelt"])
        log, printed = start({}, {"Toolbelt.Profiles": False, "Show Toolbelt": False}, disabled={"Show Toolbelt": 99},
                             wait=0)
        self.assertEqual(log["selected"], [])
        self.assertIn("'Show Toolbelt'", printed)

    def test_a_menu_item_that_fails_does_not_stop_the_start_or_the_other_item(self):
        log, printed = start({}, {"Show Toolbelt": False}, broken="Toolbelt.Profiles")
        self.assertEqual(log["selected"], ["Show Toolbelt"])
        self.assertIn("'Toolbelt.Profiles'", printed)
        log, printed = start({}, {"Toolbelt.Profiles": True}, broken="Show Toolbelt")
        self.assertEqual(log["selected"], ["Toolbelt.Profiles"])
        self.assertIn("View > Toolbelt", printed)

    def test_iterm_setting_tells_an_unset_key_from_a_failed_read(self):
        script = ('#!/bin/sh\ncase "$3" in\n  Set) echo "(\n    Claude\n)" ;;\n'
                  '  Missing) echo "The domain/default pair of ($2, $3) does not exist" >&2; exit 1 ;;\n'
                  '  Hang) exec sleep 5 ;;\n  *) echo "Could not read" >&2; exit 1 ;;\nesac\n')
        with tempfile.TemporaryDirectory() as folder:
            defaults = os.path.join(folder, "defaults")
            with open(defaults, "w") as f:
                f.write(script)
            os.chmod(defaults, 0o755)
            with mock.patch.multiple(claude_sidebar, DEFAULTS=defaults, SETTING_TIMEOUT=0.5):
                self.assertEqual(asyncio.run(claude_sidebar.iterm_setting("Set")), "(\n    Claude\n)")
                self.assertEqual(asyncio.run(claude_sidebar.iterm_setting("Missing")), "")
                self.assertIsNone(asyncio.run(claude_sidebar.iterm_setting("Broken")))
                started = time.monotonic()
                self.assertIsNone(asyncio.run(claude_sidebar.iterm_setting("Hang")))
                self.assertLess(time.monotonic() - started, 3)
            with mock.patch.object(claude_sidebar, "DEFAULTS", os.path.join(folder, "absent")):
                self.assertIsNone(asyncio.run(claude_sidebar.iterm_setting("Set")))

    def test_versions_compare_by_number_and_the_code_has_the_changelog_version(self):
        self.assertTrue(claude_sidebar.is_newer("0.10.0", "0.9.9"))
        self.assertTrue(claude_sidebar.is_newer("v0.3.0", "0.2.0"))
        self.assertFalse(claude_sidebar.is_newer("0.2.0", "v0.2.0"))
        self.assertFalse(claude_sidebar.is_newer("nightly", "0.2.0"))
        self.assertFalse(claude_sidebar.is_newer("0.3.0", ""))
        self.assertIsNone(claude_sidebar.parse_version("1.2"))
        with open(os.path.join(HERE, "CHANGELOG.md")) as f:
            released = re.findall(r"^## \[(\d+\.\d+\.\d+)\]", f.read(), re.M)
        self.assertEqual(claude_sidebar.VERSION, released[0])

    def test_install_kind_tells_the_cask_from_a_clone(self):
        with tempfile.TemporaryDirectory() as root:
            cask = os.path.join(root, "Caskroom", "iterm-claude-sidebar", "0.2.0", "iterm-claude-sidebar-0.2.0")
            clone, worktree = os.path.join(root, "clone"), os.path.join(root, "worktree")
            for folder in (cask, os.path.join(clone, ".git"), worktree):
                os.makedirs(folder)
            with open(os.path.join(worktree, ".git"), "w") as f:
                f.write("gitdir: /x/.git/worktrees/w\n")
            self.assertEqual(claude_sidebar.install_kind(os.path.join(worktree, "claude_sidebar.py")), "git")
            self.assertEqual(claude_sidebar.install_kind(os.path.join(cask, "claude_sidebar.py")), "brew")
            self.assertEqual(claude_sidebar.install_kind(os.path.join(clone, "claude_sidebar.py")), "git")
            self.assertEqual(claude_sidebar.install_kind(os.path.join(root, "claude_sidebar.py")), "")

    def test_launcher_gives_the_link_and_its_name_in_the_scripts_folder(self):
        link = "/Users/u/.config/iterm2/AppSupport/Scripts/AutoLaunch/claude_panel.py"
        with mock.patch.object(sys, "argv", [link]):
            self.assertEqual(claude_sidebar.launcher(), (link, "AutoLaunch/claude_panel.py"))
        with mock.patch.object(sys, "argv", ["/x/claude_sidebar.py"]):
            self.assertEqual(claude_sidebar.launcher(), ("", "AutoLaunch/claude_panel.py"))

    def test_the_panel_asks_first_and_the_config_wins_over_the_answer(self):
        mode = lambda: claude_sidebar.update_mode(claude_sidebar.read_updates())  # noqa: E731
        with tempfile.TemporaryDirectory() as folder, update_sandbox(folder):
            self.assertEqual(mode(), "ask")
            self.assertEqual(claude_sidebar.update_banner(), {"kind": "ask"})
            self.assertEqual(claude_sidebar.update_answer("weekly")[0], "400 Bad Request")
            claude_sidebar._updates["due"] = 10 ** 12
            self.assertEqual(claude_sidebar.update_answer("auto"), ("200 OK", "ok"))
            self.assertEqual(claude_sidebar.read_updates()["consent"], "auto")
            self.assertEqual(claude_sidebar._updates["due"], 0)
            self.assertIsNone(claude_sidebar.update_banner())
            with mock.patch.dict(claude_sidebar.CONFIG, updates="off"):
                self.assertEqual(mode(), "off")
            # a config that cannot be used never turns updates on, whatever the answer was
            with mock.patch.dict(claude_sidebar.CONFIG, error="config.toml: bad value"):
                self.assertEqual(mode(), "off")
            with mock.patch.dict(claude_sidebar.CONFIG, updates="off", updates_invalid=True):
                self.assertEqual(mode(), "off")
                self.assertEqual(claude_sidebar.update_banner(), {"kind": "config"})
            # a wrong notifications value says so only when there is nothing else to show: it never hides the question
            with mock.patch.dict(claude_sidebar.CONFIG, notifications_invalid=True):
                with mock.patch.object(claude_sidebar, "update_mode", lambda state: "ask"):
                    self.assertEqual(claude_sidebar.update_banner(), {"kind": "ask"})
                claude_sidebar._updates["notice"] = claude_sidebar.VERSION
                self.assertEqual(claude_sidebar.update_banner()["kind"], "done")
                claude_sidebar._updates["notice"] = ""
                self.assertEqual(claude_sidebar.update_banner(), {"kind": "notifications_config"})
            open(os.path.join(folder, "file"), "w").close()
            with mock.patch.object(claude_sidebar, "UPDATES_PATH", os.path.join(folder, "file", "updates.json")):
                status, text = claude_sidebar.update_answer("off")
            self.assertEqual(status, "500 Internal Server Error")
            self.assertIn("updates.json", text)

    def test_latest_release_reads_the_tag_and_ignores_anything_else(self):
        calls = []
        answers = iter(['{"tag_name": "v0.3.0", "html_url": "x"}', "", '{"message": "API rate limit exceeded"}',
                        "[1]", '{"tag_name": "nightly"}'])
        with mock.patch.object(claude_sidebar, "run", canned(lambda args: next(answers), calls)):
            self.assertEqual([asyncio.run(claude_sidebar.latest_release()) for _ in range(5)],
                             ["0.3.0", "", "", "", ""])
        self.assertEqual(calls[0][-1], "https://api.github.com/repos/filnik/iterm-claude-sidebar/releases/latest")

    def test_update_tick_checks_only_when_allowed_and_installs_once_per_period(self):
        installs, calls = [], []

        async def install(version):
            installs.append(version)
        release = canned('{"tag_name": "v9.0.0"}', calls)
        with tempfile.TemporaryDirectory() as folder, update_sandbox(folder), \
                mock.patch.object(claude_sidebar, "run", release), \
                mock.patch.object(claude_sidebar, "install_update", install), \
                mock.patch.object(claude_sidebar, "install_kind", lambda: "brew"):
            asyncio.run(claude_sidebar.update_tick(1000))
            self.assertEqual(calls, [])
            claude_sidebar.update_answer("auto")
            asyncio.run(claude_sidebar.update_tick(1000))
            self.assertEqual(installs, ["9.0.0"])
            self.assertEqual(claude_sidebar.read_updates()["attempt"], {"version": "9.0.0", "at": 1000})
            asyncio.run(claude_sidebar.update_tick(1001))
            self.assertEqual(len(calls), 1)
            claude_sidebar._updates["due"] = 0
            asyncio.run(claude_sidebar.update_tick(2000))
            self.assertEqual((len(calls), installs), (2, ["9.0.0"]))
            self.assertEqual(claude_sidebar.update_banner(), {"kind": "available", "version": "9.0.0", "install": True})
            claude_sidebar._updates["due"] = 0
            asyncio.run(claude_sidebar.update_tick(2000 + claude_sidebar.UPDATE_EVERY))
            self.assertEqual(installs, ["9.0.0", "9.0.0"])
        with tempfile.TemporaryDirectory() as folder, update_sandbox(folder, updates="auto"), \
                mock.patch.object(claude_sidebar, "run", canned("")), \
                mock.patch.object(claude_sidebar, "install_kind", lambda: "brew"):
            asyncio.run(claude_sidebar.update_tick(1000))
            self.assertEqual(claude_sidebar._updates["due"], 1000 + claude_sidebar.UPDATE_RETRY)
            self.assertNotIn("checked", claude_sidebar.read_updates())

        def answer_off_meanwhile(args):
            claude_sidebar.update_answer("off")
            return '{"tag_name": "v9.0.0"}'
        installs.clear()
        with tempfile.TemporaryDirectory() as folder, update_sandbox(folder), \
                mock.patch.object(claude_sidebar, "run", canned(answer_off_meanwhile)), \
                mock.patch.object(claude_sidebar, "install_update", install), \
                mock.patch.object(claude_sidebar, "install_kind", lambda: "brew"):
            claude_sidebar.update_answer("auto")
            asyncio.run(claude_sidebar.update_tick(1000))
            self.assertEqual(installs, [])
            self.assertEqual(claude_sidebar.read_updates(), {"consent": "off", "checked": 1000, "latest": "9.0.0"})
            self.assertIsNone(claude_sidebar.update_banner())
        for mode, kind in (("notify", "brew"), ("auto", "git")):
            installs.clear()
            with tempfile.TemporaryDirectory() as folder, update_sandbox(folder, updates=mode), \
                    mock.patch.object(claude_sidebar, "run", release), \
                    mock.patch.object(claude_sidebar, "install_update", install), \
                    mock.patch.object(claude_sidebar, "install_kind", lambda: kind):
                asyncio.run(claude_sidebar.update_tick(1000))
                self.assertEqual(installs, [])
                self.assertEqual(claude_sidebar.update_banner()["kind"], "available")

    def test_update_start_notices_a_newer_version_than_the_last_one_that_ran(self):
        with tempfile.TemporaryDirectory() as folder, update_sandbox(folder):
            claude_sidebar.update_start(100)
            self.assertEqual(claude_sidebar._updates["notice"], "")
            self.assertEqual(claude_sidebar.read_updates()["seen"], claude_sidebar.VERSION)
            self.assertEqual(claude_sidebar._updates["due"], 100 + claude_sidebar.UPDATE_FIRST_CHECK)
            claude_sidebar.write_updates({"seen": "0.0.1", "consent": "off", "latest": "9.0.0"})
            claude_sidebar.update_start(200)
            # with updates off, only the notice of the update already made
            self.assertEqual(claude_sidebar.update_banner(), {"kind": "done", "version": claude_sidebar.VERSION})
            self.assertEqual(claude_sidebar.read_updates()["seen"], claude_sidebar.VERSION)
            claude_sidebar.write_updates({"seen": claude_sidebar.VERSION, "consent": "auto", "checked": 150})
            claude_sidebar.update_start(200)
            self.assertEqual(claude_sidebar._updates["due"], 150 + claude_sidebar.UPDATE_EVERY)
            self.assertEqual(claude_sidebar.update_banner()["kind"], "available")

    def test_install_update_runs_the_updater_detached_and_reports_what_failed(self):
        # the cask's postflight runs pkill -f with this pattern: it must stop the panel, never the updater
        postflight = re.compile(r"/Scripts/AutoLaunch/claude_panel\.py$")
        link = "/Users/u/.config/iterm2/AppSupport/Scripts/AutoLaunch/claude_panel.py"
        with tempfile.TemporaryDirectory() as folder, update_sandbox(folder, updates="auto"), \
                mock.patch.object(claude_sidebar, "find_binary", lambda configured, name: "/x/brew"), \
                mock.patch.object(claude_sidebar, "launcher", lambda: (link, "AutoLaunch/claude_panel.py")):
            with mock.patch.object(claude_sidebar, "UPDATER", 'echo "$1|$2|$3|$CLAUDE_SIDEBAR_LINK|$CLAUDE_SIDEBAR_SCRIPT"; '
                                   'ps -o command= -p $$; exit 3'):
                asyncio.run(claude_sidebar.install_update("9.0.0"))
            with open(claude_sidebar.UPDATE_LOG) as f:
                args, command = f.read().splitlines()[:2]
            self.assertEqual(args, f"/x/brew|{os.getpid()}|/usr/bin/osascript|{link}|AutoLaunch/claude_panel.py")
            self.assertTrue(postflight.search(link))
            self.assertIsNone(postflight.search(command.rstrip()), command)
            self.assertEqual(claude_sidebar.update_banner(),
                             {"kind": "failed", "version": "9.0.0", "log": claude_sidebar.UPDATE_LOG.replace(
                                 os.path.expanduser("~"), "~", 1),
                              "install": claude_sidebar.install_kind() in ("brew", "git")})
            with mock.patch.object(claude_sidebar, "UPDATER", "exit 0"):
                asyncio.run(claude_sidebar.install_update("9.0.0"))
            self.assertEqual((claude_sidebar._updates["failed"], claude_sidebar._updates["installing"]), ("", ""))
            started = time.monotonic()
            with mock.patch.multiple(claude_sidebar, UPDATER="sleep 30", UPDATER_TIMEOUT=0.3):
                asyncio.run(claude_sidebar.install_update("9.0.0"))
            self.assertLess(time.monotonic() - started, 10)
            self.assertEqual((claude_sidebar._updates["failed"], claude_sidebar._updates["installing"]), ("9.0.0", ""))
            with open(claude_sidebar.UPDATE_LOG) as f:
                self.assertIn("stopped after", f.read())
            with mock.patch.object(claude_sidebar, "find_binary", lambda configured, name: None):
                asyncio.run(claude_sidebar.install_update("9.1.0"))
            self.assertEqual(claude_sidebar._updates["failed"], "9.1.0")
            with open(claude_sidebar.UPDATE_LOG) as f:
                self.assertIn("brew not found", f.read())

    def test_updater_restarts_the_panel_only_when_brew_upgraded_it(self):
        def alive(pid):
            try:
                os.kill(pid, 0)
                return True
            except ProcessLookupError:
                return False
        brew = ('#!/bin/sh\n[ "$1" = update ] && exit 0\ncase "$FAKE" in\n'
                '  move) rm -f "$CLAUDE_SIDEBAR_LINK"; ln -s "$NEW" "$CLAUDE_SIDEBAR_LINK" ;;\n'
                '  stop) kill "$PANEL" ;;\n  fail) exit 1 ;;\nesac\n')
        with tempfile.TemporaryDirectory() as folder:
            for name, text in (("brew", brew), ("osascript", '#!/bin/sh\necho "$@" >> "$OSA"\n')):
                with open(os.path.join(folder, name), "w") as f:
                    f.write(text)
                os.chmod(os.path.join(folder, name), 0o755)
            link, osa = os.path.join(folder, "claude_panel.py"), os.path.join(folder, "osa.log")
            for fake, restarted, status in (("move", True, 0), ("stop", True, 0), ("none", False, 0), ("fail", False, 1)):
                for stale in (link, osa):
                    if os.path.lexists(stale):
                        os.remove(stale)
                os.symlink(os.path.join(folder, "0.3.0", "claude_panel.py"), link)
                # the panel: a process nobody waits for, so that it is gone once stopped
                panel = int(subprocess.run(["/bin/sh", "-c", "sleep 30 >/dev/null 2>&1 & echo $!"],
                                           capture_output=True, text=True).stdout)
                env = dict(os.environ, FAKE=fake, PANEL=str(panel), NEW=os.path.join(folder, "0.3.1", "x"), OSA=osa,
                           CLAUDE_SIDEBAR_LINK=link, CLAUDE_SIDEBAR_SCRIPT="AutoLaunch/claude_panel.py")
                try:
                    result = subprocess.run(["/bin/sh", "-c", claude_sidebar.UPDATER, "sh", os.path.join(folder, "brew"),
                                             str(panel), os.path.join(folder, "osascript")], env=env, timeout=20)
                    for _ in range(50):
                        if not restarted or not alive(panel):
                            break
                        time.sleep(0.1)
                    self.assertEqual(result.returncode, status, fake)
                    self.assertEqual(not alive(panel), restarted, fake)
                    self.assertEqual(os.path.exists(osa), restarted, fake)
                    if restarted:
                        with open(osa) as f:
                            self.assertTrue(f.read().rstrip().endswith("AutoLaunch/claude_panel.py"), fake)
                finally:
                    if alive(panel):
                        os.kill(panel, 15)

    def test_update_now_installs_at_once_with_brew_or_git_and_only_a_newer_release(self):
        runs = []

        async def install(version):
            runs.append(("brew", version))

        async def pull(version):
            runs.append(("git", version))

        async def answer(kind, latest="9.0.0", installing=""):
            with mock.patch.object(claude_sidebar, "install_kind", lambda: kind):
                claude_sidebar._updates.update(latest=latest, installing=installing, failed="")
                reply = claude_sidebar.update_answer("now")
                await asyncio.sleep(0)  # the update runs after the reply
                return reply
        with tempfile.TemporaryDirectory() as folder, update_sandbox(folder, updates="notify"), \
                mock.patch.multiple(claude_sidebar, install_update=install, pull_update=pull):
            self.assertEqual(asyncio.run(answer("brew")), ("200 OK", "ok"))
            # past the 6 hours between attempts, and recorded so that the automatic one waits
            self.assertEqual(claude_sidebar.read_updates()["attempt"]["version"], "9.0.0")
            self.assertEqual(asyncio.run(answer("git")), ("200 OK", "ok"))
            self.assertEqual(runs, [("brew", "9.0.0"), ("git", "9.0.0")])
            self.assertEqual(asyncio.run(answer("brew", installing="9.0.0")), ("200 OK", "ok"))
            self.assertEqual(asyncio.run(answer("")), ("400 Bad Request", "bad request"))
            self.assertEqual(asyncio.run(answer("brew", latest=claude_sidebar.VERSION)), ("400 Bad Request", "bad request"))
            self.assertEqual(len(runs), 2)
            with mock.patch.object(claude_sidebar, "install_kind", lambda: ""):
                claude_sidebar._updates.update(latest="9.0.0", installing="", failed="")
                self.assertEqual(claude_sidebar.update_banner(), {
                    "kind": "available", "version": "9.0.0",
                    "command": "https://github.com/filnik/iterm-claude-sidebar/releases/latest"})

    def test_pull_update_pulls_the_clone_restarts_the_panel_and_reports_what_failed(self):
        def git(*args, cwd=None):
            subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True,
                           env=dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
                                    GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t"))
        restarts = []
        # the real restart stops the process it runs in
        with tempfile.TemporaryDirectory() as folder, update_sandbox(folder, updates="notify"), \
                mock.patch.object(claude_sidebar, "restart_after_upgrade", lambda: restarts.append(True)):
            origin, clone = os.path.join(folder, "origin"), os.path.join(folder, "clone")
            git("init", "-q", "-b", "main", origin)
            git("commit", "-q", "--allow-empty", "-m", "one", cwd=origin)
            git("clone", "-q", origin, clone)
            git("commit", "-q", "--allow-empty", "-m", "two", cwd=origin)
            asyncio.run(claude_sidebar.pull_update("9.0.0", folder=clone))
            self.assertEqual((claude_sidebar._updates["failed"], claude_sidebar._updates["installing"]), ("", ""))
            self.assertEqual(restarts, [True])
            log = subprocess.run(["git", "-C", clone, "log", "-1", "--format=%s"], capture_output=True, text=True)
            self.assertEqual(log.stdout.strip(), "two")
            asyncio.run(claude_sidebar.pull_update("9.1.0", folder=os.path.join(folder, "not-a-clone")))
            self.assertEqual((claude_sidebar._updates["failed"], restarts), ("9.1.0", [True]))
            with open(claude_sidebar.UPDATE_LOG) as f:
                self.assertIn("not-a-clone", f.read())

    def test_install_update_makes_the_log_folder_it_writes_to(self):
        with tempfile.TemporaryDirectory() as folder, update_sandbox(folder), \
                mock.patch.multiple(claude_sidebar, UPDATE_LOG=os.path.join(folder, "cache", "claude-sidebar", "update.log"),
                                    UPDATER="echo upgraded"), \
                mock.patch.object(claude_sidebar, "find_binary", lambda configured, name: "/bin/echo"):
            asyncio.run(claude_sidebar.install_update("9.0.0"))
            self.assertEqual(claude_sidebar._updates["failed"], "")
            with open(claude_sidebar.UPDATE_LOG) as f:
                self.assertEqual(f.read(), "upgraded\n")

    def test_restarter_stops_the_panel_and_has_iterm2_start_it_once_it_is_gone(self):
        with tempfile.TemporaryDirectory() as folder:
            osa, log = os.path.join(folder, "osascript"), os.path.join(folder, "osa.log")
            with open(osa, "w") as f:
                f.write('#!/bin/sh\nkill -0 "$PANEL" 2>/dev/null && echo "panel alive" >> "$OSA"\necho "$@" >> "$OSA"\n')
            os.chmod(osa, 0o755)
            # a panel that takes half a second to stop, and that nobody waits for: the relaunch waits until it is gone
            panel = int(subprocess.run(
                ["/bin/sh", "-c", "(trap 'sleep 0.5; exit 0' TERM; while :; do sleep 0.1; done) >/dev/null 2>&1 & echo $!"],
                capture_output=True, text=True).stdout)
            try:
                result = subprocess.run(["/bin/sh", "-c", claude_sidebar.RESTARTER, "sh", str(panel), osa], timeout=20,
                                        env=dict(os.environ, PANEL=str(panel), OSA=log,
                                                 CLAUDE_SIDEBAR_SCRIPT="AutoLaunch/claude_panel.py"))
                self.assertEqual(result.returncode, 0)
                with open(log) as f:
                    self.assertEqual(f.read().splitlines()[-1].split()[-1], "AutoLaunch/claude_panel.py")
                with open(log) as f:
                    self.assertNotIn("panel alive", f.read())
            finally:
                with contextlib.suppress(ProcessLookupError):
                    os.kill(panel, 9)

    def test_restart_after_upgrade_runs_the_restarter_detached_but_not_during_an_update(self):
        with tempfile.TemporaryDirectory() as folder, update_sandbox(folder), \
                mock.patch.multiple(claude_sidebar, OSASCRIPT="osa",
                                    RESTARTER='echo "$1|$2|$CLAUDE_SIDEBAR_SCRIPT"; ps -o command= -p $$'), \
                mock.patch.object(claude_sidebar.sys, "argv", ["/x/Scripts/AutoLaunch/claude_panel.py"]):
            claude_sidebar._updates["installing"] = "9.0.0"
            claude_sidebar.restart_after_upgrade(pid=123)
            self.assertFalse(os.path.exists(claude_sidebar.UPDATE_LOG))
            claude_sidebar._updates["installing"] = ""
            before = set(claude_sidebar._background)
            claude_sidebar.restart_after_upgrade(pid=123)
            claude_sidebar.restart_after_upgrade(pid=123)  # a second signal: the restart is under way
            (proc,) = set(claude_sidebar._background) - before
            claude_sidebar._background.discard(proc)
            proc.wait(10)
            with open(claude_sidebar.UPDATE_LOG) as f:
                lines = f.read().splitlines()
            self.assertEqual(lines[:2], ["a new version is in place: starting the panel again",
                                         "123|osa|AutoLaunch/claude_panel.py"])
            # the cask's postflight signals every process whose command line ends with the launcher
            self.assertFalse(re.search(r"/Scripts/AutoLaunch/claude_panel\.py$", lines[2]), lines[2])

    def test_main_restarts_the_panel_on_sigusr1(self):
        called = []

        async def signal_self():
            os.kill(os.getpid(), signal.SIGUSR1)
            await asyncio.sleep(0.2)
        # no reload, which would bring back the real restart: it stops the process it runs in
        with mock.patch.object(claude_sidebar, "restart_after_upgrade", lambda: called.append(True)), \
                mock.patch.object(claude_sidebar, "live", lambda: claude_sidebar):
            start({"NoSyncDynamicTools": None}, {}, after=signal_self)
        self.assertEqual(called, [True])

    def test_api_body_has_the_cards_and_the_update_line(self):
        async def cards(app):
            return [{"pid": 1}]
        with tempfile.TemporaryDirectory() as folder, update_sandbox(folder), \
                mock.patch.object(claude_sidebar, "snapshot", cards):
            self.assertEqual(asyncio.run(claude_sidebar.api_body(None)), {"rows": [{"pid": 1}], "update": {"kind": "ask"}})
            claude_sidebar._updates["installing"] = "9.0.0"
            self.assertEqual(asyncio.run(claude_sidebar.api_body(None))["update"], {"kind": "installing", "version": "9.0.0"})


if __name__ == "__main__":
    unittest.main()
