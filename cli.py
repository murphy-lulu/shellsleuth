"""CLI entry point: .venv\\Scripts\\python.exe cli.py "磁盘为什么满了？" """
from __future__ import annotations

import argparse
import dataclasses
import sys

from agent import run_agent
from config import load_settings


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="终端排查 Agent（只读诊断）")
    parser.add_argument("question", nargs="?", help="自然语言问题，例如：磁盘为什么满了？")
    parser.add_argument("--max-rounds", type=int, default=None, help="覆盖 .env 中的 MAX_ROUNDS")
    args = parser.parse_args()
    question = (args.question or input("问题> ")).strip()
    if not question:
        raise SystemExit("问题不能为空")

    settings = load_settings()
    if args.max_rounds:
        settings = dataclasses.replace(settings, max_rounds=args.max_rounds)

    print(f"问题: {question}")
    print(f"模型: {settings.model}   目标: {settings.ssh_user}@{settings.ssh_host}   最多 {settings.max_rounds} 轮")
    print("-" * 66)
    result = run_agent(question, settings)
    print("-" * 66)
    print(result["answer"])
    print("-" * 66)
    if result["error"]:
        print(f"ERROR: {result['error']}")
    print(
        f"轮数: {result['rounds']}  命令数: {result['tool_calls']}  被拒: {result['denied']}  "
        f"tokens: {result['usage']['total_tokens']}  trace: {result['trace_file']}"
    )


if __name__ == "__main__":
    main()
