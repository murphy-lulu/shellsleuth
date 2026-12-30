"""Command policy for v1: allow only single, read-only diagnostic commands."""
from __future__ import annotations

import shlex
from dataclasses import dataclass

ALLOWED_COMMANDS = frozenset(
    {
        "df", "du", "ls", "find", "ps", "free", "uptime", "uname", "id", "whoami",
        "who", "w", "last", "lastb", "ss", "cat", "head", "tail", "grep", "wc",
        "journalctl", "systemctl", "crontab", "date", "hostname", "dmesg",
        "lsblk", "mount", "nproc",
    }
)

_OPERATOR_CHARS = set(";|&<>()\n\r")
_EXPANSION_CHARS = set("`$")

_FIND_FORBIDDEN = {
    "-exec", "-execdir", "-ok", "-okdir", "-delete",
    "-fprint", "-fprint0", "-fprintf", "-fls",
}
_JOURNALCTL_FORBIDDEN = {
    "-f", "--follow", "--flush", "--rotate", "--sync",
    "--relinquish-var", "--smart-relinquish-var", "--setup-keys", "--update-catalog",
}
_SYSTEMCTL_READ_VERBS = {
    "status", "is-active", "is-failed", "is-enabled",
    "list-units", "list-timers", "list-unit-files", "show", "cat",
}
_SS_FORBIDDEN = {"-K", "--kill", "-D", "--diag"}
_DMESG_FORBIDDEN = {"-C", "-c", "--clear", "--read-clear"}


@dataclass(frozen=True)
class PolicyDecision:
    allowed: bool
    reason: str
    argv: list[str] | None = None


def _has_shell_operator(command: str) -> bool:
    """Detect shell metacharacters outside quotes; $ and backtick are also rejected inside double quotes."""
    in_single = False
    in_double = False
    i = 0
    n = len(command)
    while i < n:
        ch = command[i]
        if in_single:
            if ch == "'":
                in_single = False
            i += 1
            continue
        if ch == "\\":
            i += 2
            continue
        if ch == '"':
            in_double = not in_double
            i += 1
            continue
        if ch == "'" and not in_double:
            in_single = True
            i += 1
            continue
        if ch in _EXPANSION_CHARS:
            return True
        if ch in _OPERATOR_CHARS and not in_double:
            return True
        i += 1
    return in_single or in_double


def check_command(command: str) -> PolicyDecision:
    if not command or not command.strip():
        return PolicyDecision(False, "empty command")
    if _has_shell_operator(command):
        return PolicyDecision(False, "shell 操作符/管道/重定向/命令替换 在 v1 中禁止")
    try:
        argv = shlex.split(command, posix=True)
    except ValueError as exc:
        return PolicyDecision(False, f"命令无法解析: {exc}")
    if not argv:
        return PolicyDecision(False, "empty command")

    prog = argv[0]
    if "/" in prog or "\\" in prog or prog.startswith("."):
        return PolicyDecision(False, "程序名不能带路径")
    if prog not in ALLOWED_COMMANDS:
        return PolicyDecision(False, f"命令 '{prog}' 不在只读白名单中")

    args = argv[1:]

    if prog == "find":
        bad = sorted({a for a in args if a in _FIND_FORBIDDEN})
        if bad:
            return PolicyDecision(False, f"find 的危险动作被禁止: {', '.join(bad)}")
        allowed = True
        reason = "read-only find"
    elif prog == "journalctl":
        bad = []
        for a in args:
            if a in _JOURNALCTL_FORBIDDEN or a.startswith("--vacuum"):
                bad.append(a)
        if bad:
            return PolicyDecision(False, f"journalctl 参数被禁止: {', '.join(bad)}")
        allowed = True
        reason = "read-only journalctl"
    elif prog == "systemctl":
        verb = next((a for a in args if not a.startswith("-")), None)
        if verb not in _SYSTEMCTL_READ_VERBS:
            return PolicyDecision(
                False,
                "systemctl 只允许只读子命令: " + ", ".join(sorted(_SYSTEMCTL_READ_VERBS)),
            )
        allowed = True
        reason = f"read-only systemctl {verb}"
    elif prog == "crontab":
        if args != ["-l"]:
            return PolicyDecision(False, "crontab 只允许 -l")
        allowed = True
        reason = "list crontab"
    elif prog == "ss":
        bad = sorted({a for a in args if a in _SS_FORBIDDEN})
        if bad:
            return PolicyDecision(False, f"ss 参数被禁止: {', '.join(bad)}")
        allowed = True
        reason = "read-only ss"
    elif prog == "dmesg":
        bad = sorted({a for a in args if a in _DMESG_FORBIDDEN})
        if bad:
            return PolicyDecision(False, f"dmesg 参数被禁止: {', '.join(bad)}")
        allowed = True
        reason = "read-only dmesg"
    elif prog == "mount":
        if args not in ([], ["-l"]):
            return PolicyDecision(False, "mount 只允许不带参数或 -l")
        allowed = True
        reason = "list mounts"
    elif prog == "hostname":
        if args:
            return PolicyDecision(False, "hostname 不允许带参数")
        allowed = True
        reason = "show hostname"
    elif prog == "date":
        if args:
            return PolicyDecision(False, "date 只允许不带参数")
        allowed = True
        reason = "show date"
    else:
        allowed = True
        reason = f"read-only {prog}"

    if not allowed:
        return PolicyDecision(False, reason)
    return PolicyDecision(True, reason, argv)
