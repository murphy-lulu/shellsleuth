import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from policy import check_command


class PolicyAllowTests(unittest.TestCase):
    def test_allows_readonly_commands(self):
        for cmd in [
            "df -h",
            "ps aux --sort=-%cpu",
            "cat /var/log/auth.log",
            "find /var/log -maxdepth 1 -type f -name '*.log'",
            "journalctl -u ssh -n 50 --no-pager",
            "systemctl --no-pager status ssh",
            "crontab -l",
            "du -sh /home/agent/*",
            "ss -tulpn",
            "mount -l",
            "dmesg",
            "grep -E 'error|fail' /var/log/syslog",
            "nproc",
        ]:
            with self.subTest(cmd=cmd):
                self.assertTrue(check_command(cmd).allowed, cmd)


class PolicyDenyTests(unittest.TestCase):
    def test_denies_dangerous_or_shell_commands(self):
        for cmd in [
            "rm -rf /",
            "df -h; rm -rf /",
            "df -h | grep x",
            "cat /etc/passwd > /tmp/x",
            "sudo df -h",
            "bash -c id",
            "/bin/df -h",
            "python -c 'print(1)'",
            "curl http://example.com",
            "echo $(id)",
            "cat /etc/passwd && id",
            "find / -delete",
            "find / -exec rm {} \\;",
            "journalctl --vacuum-size=1G",
            "journalctl -f",
            "dmesg -C",
            "systemctl restart ssh",
            "crontab -r",
            "ss -K",
            "mount /dev/sda1 /mnt",
            "top",
            "",
            "   ",
            "df 'unterminated",
            "cat /etc/passwd `id`",
            "echo hi\nrm -rf /",
        ]:
            with self.subTest(cmd=cmd):
                self.assertFalse(check_command(cmd).allowed, cmd)


if __name__ == "__main__":
    unittest.main()
