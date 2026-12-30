"""Step 3 check: SSH to the Kali VM and run read-only commands. Run: .venv\\Scripts\\python.exe probe_ssh.py"""
import paramiko

from config import load_settings


def run(client: paramiko.SSHClient, cmd: str) -> tuple[int, str, str]:
    _stdin, stdout, stderr = client.exec_command(cmd, timeout=15)
    out = stdout.read().decode(errors="replace")
    err = stderr.read().decode(errors="replace")
    code = stdout.channel.recv_exit_status()
    return code, out, err


def main() -> None:
    s = load_settings()
    client = paramiko.SSHClient()
    # Lab VM only. Later we pin the host key instead of auto-accepting.
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(
        s.ssh_host,
        port=s.ssh_port,
        username=s.ssh_user,
        password=s.ssh_password,
        timeout=10,
    )
    try:
        for cmd in ("uname -a", "id", "df -h /"):
            code, out, err = run(client, cmd)
            print(f"$ {cmd}  (exit={code})")
            print(out.rstrip())
            if err.strip():
                print("stderr:", err.rstrip())
    finally:
        client.close()


if __name__ == "__main__":
    main()
