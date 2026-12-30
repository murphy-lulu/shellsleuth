"""Load configuration from .env. Secrets stay in .env, which is git-ignored."""
import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    api_key: str
    base_url: str
    model: str
    ssh_host: str
    ssh_port: int
    ssh_user: str
    ssh_password: str
    max_rounds: int
    command_timeout: int


def load_settings() -> Settings:
    required = ("DEEPSEEK_API_KEY", "KALI_HOST", "KALI_USER", "KALI_PASSWORD")
    missing = [k for k in required if not os.getenv(k)]
    if missing:
        raise SystemExit("Missing in .env: " + ", ".join(missing))
    return Settings(
        api_key=os.environ["DEEPSEEK_API_KEY"],
        base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        model=os.getenv("DEEPSEEK_MODEL", "deepseek-chat"),
        ssh_host=os.getenv("KALI_HOST", ""),
        ssh_port=int(os.getenv("KALI_PORT", "22")),
        ssh_user=os.getenv("KALI_USER", ""),
        ssh_password=os.environ["KALI_PASSWORD"],
        max_rounds=int(os.getenv("MAX_ROUNDS", "8")),
        command_timeout=int(os.getenv("COMMAND_TIMEOUT", "15")),
    )
