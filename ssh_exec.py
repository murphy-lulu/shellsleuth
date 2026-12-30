"""SSH execution helper: one command in, bounded result out. Never raises on remote failures."""
from __future__ import annotations

import socket
import time
from dataclasses import asdict, dataclass

import paramiko


@dataclass
class CommandResult:
    command: str
    exit_code: int | None
    stdout: str
    stderr: str
    duration_ms: int
    timed_out: bool = False
    truncated: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


def _truncate(text: str, limit: int) -> tuple[str, bool]:
    if len(text) <= limit:
        return text, False
    head = limit * 3 // 4
    tail = limit - head
    marker = f"\n...[truncated {len(text) - limit} chars]...\n"
    return text[:head] + marker + text[-tail:], True


class SSHExecutor:
    """Keeps one SSH connection open and runs single commands on the target."""

    def __init__(
        self,
        host: str,
        port: int,
        username: str,
        password: str,
        timeout: int = 15,
        max_output_chars: int = 4000,
    ) -> None:
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.timeout = timeout
        self.max_output_chars = max_output_chars
        self._client: paramiko.SSHClient | None = None

    def connect(self) -> None:
        client = paramiko.SSHClient()
        # Lab VM only. Project 2 pins the host key instead of auto-accepting.
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        client.connect(
            self.host,
            port=self.port,
            username=self.username,
            password=self.password,
            timeout=10,
            banner_timeout=10,
            auth_timeout=10,
        )
        self._client = client

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    def run(self, command: str, timeout: int | None = None) -> CommandResult:
        timeout = self.timeout if timeout is None else timeout
        if self._client is None:
            self.connect()
        start = time.monotonic()
        stdout_text = ""
        stderr_text = ""
        exit_code: int | None = None
        timed_out = False
        try:
            _stdin, stdout, stderr = self._client.exec_command(command, timeout=timeout)
            stdout_text = stdout.read().decode("utf-8", errors="replace")
            stderr_text = stderr.read().decode("utf-8", errors="replace")
            exit_code = stdout.channel.recv_exit_status()
        except socket.timeout:
            timed_out = True
            self.close()  # drop the connection so a stuck command cannot poison the next call
        except Exception as exc:  # connection dropped, etc.
            stderr_text = f"[executor error] {type(exc).__name__}: {exc}"
            self.close()
        duration_ms = int((time.monotonic() - start) * 1000)
        stdout_text, cut_out = _truncate(stdout_text, self.max_output_chars)
        stderr_text, cut_err = _truncate(stderr_text, self.max_output_chars)
        return CommandResult(
            command=command,
            exit_code=exit_code,
            stdout=stdout_text,
            stderr=stderr_text,
            duration_ms=duration_ms,
            timed_out=timed_out,
            truncated=cut_out or cut_err,
        )
