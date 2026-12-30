"""Run the triage-agent evaluation on the Kali VM.

Usage (from the project root):
    .venv\\Scripts\\python.exe eval\\run_eval.py
    .venv\\Scripts\\python.exe eval\\run_eval.py --only cpu_hog big_file

For every scenario: cleanup -> setup -> verify -> ask agent -> grade -> teardown.
Writes eval/results.json and prints a markdown summary table.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from agent import run_agent  # noqa: E402
from config import load_settings  # noqa: E402
from scenarios import CLEANUP_COMMANDS, SCENARIOS  # noqa: E402
from ssh_exec import SSHExecutor  # noqa: E402

SETUP_TIMEOUT = 180


def cleanup_all(executor: SSHExecutor) -> None:
    for cmd in CLEANUP_COMMANDS:
        executor.run(cmd, timeout=30)


def grade(answer: str, groups: tuple[tuple[str, ...], ...]) -> tuple[bool, list]:
    missing = []
    for group in groups:
        if not any(re.search(pattern, answer, re.IGNORECASE) for pattern in group):
            missing.append(list(group))
    return (not missing), missing


def main() -> None:
    parser = argparse.ArgumentParser(description="终端排查 Agent 评测")
    parser.add_argument("--only", nargs="*", default=None, help="只跑指定场景 id")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    settings = load_settings()
    scenarios = [sc for sc in SCENARIOS if not args.only or sc.id in args.only]
    executor = SSHExecutor(
        settings.ssh_host,
        settings.ssh_port,
        settings.ssh_user,
        settings.ssh_password,
        timeout=30,
    )
    trace_dir = PROJECT_ROOT / "runs" / "eval"
    results: list[dict] = []
    started_at = datetime.now().isoformat(timespec="seconds")
    try:
        cleanup_all(executor)
        for sc in scenarios:
            print(f"\n=== [{sc.id}] {sc.title} ===", flush=True)
            record: dict = {
                "id": sc.id,
                "title": sc.title,
                "question": sc.question,
                "status": "ok",
                "passed": False,
                "missing_groups": [],
            }
            try:
                if sc.setup:
                    r = executor.run(sc.setup, timeout=SETUP_TIMEOUT)
                    if r.exit_code != 0:
                        record["status"] = "setup_failed"
                        record["detail"] = (r.stderr or r.stdout)[-500:]
                if record["status"] == "ok":
                    v = executor.run(sc.verify, timeout=30)
                    if v.exit_code != 0:
                        record["status"] = "verify_failed"
                        record["detail"] = (v.stderr or v.stdout)[-500:]
                if record["status"] == "ok":
                    t0 = time.monotonic()
                    res = run_agent(
                        sc.question, settings, trace_dir=str(trace_dir), progress=False
                    )
                    record["elapsed_ms"] = int((time.monotonic() - t0) * 1000)
                    record.update(
                        {
                            "answer": res["answer"],
                            "rounds": res["rounds"],
                            "tool_calls": res["tool_calls"],
                            "denied": res["denied"],
                            "usage": res["usage"],
                            "trace_file": res["trace_file"],
                            "error": res["error"],
                        }
                    )
                    if res["error"]:
                        record["status"] = "agent_error"
                    passed, missing = grade(res["answer"], sc.keyword_groups)
                    record["passed"] = bool(passed) and res["error"] is None
                    record["missing_groups"] = missing
            except Exception as exc:
                record["status"] = "harness_error"
                record["detail"] = f"{type(exc).__name__}: {exc}"
            finally:
                try:
                    cleanup_all(executor)
                except Exception:
                    pass
            results.append(record)
            usage = record.get("usage") or {}
            print(
                f"    -> {'PASS' if record['passed'] else 'FAIL'}  "
                f"rounds={record.get('rounds')} cmds={record.get('tool_calls')} "
                f"denied={record.get('denied')} tokens={usage.get('total_tokens')} "
                f"elapsed={record.get('elapsed_ms')}ms",
                flush=True,
            )
            if record.get("error"):
                print(f"    error: {record['error']}", flush=True)
            if record.get("detail"):
                print(f"    detail: {record['detail']}", flush=True)
    finally:
        executor.close()

    passed_n = sum(1 for r in results if r["passed"])
    total = len(results)
    oks = [r for r in results if r["status"] == "ok" and r.get("usage")]
    summary = {
        "started_at": started_at,
        "model": settings.model,
        "host": settings.ssh_host,
        "passed": passed_n,
        "total": total,
        "pass_rate": round(passed_n / total, 3) if total else 0,
        "avg_rounds": round(sum(r["rounds"] for r in oks) / len(oks), 2) if oks else 0,
        "avg_tool_calls": round(sum(r["tool_calls"] for r in oks) / len(oks), 2) if oks else 0,
        "avg_elapsed_ms": round(sum(r["elapsed_ms"] for r in oks) / len(oks)) if oks else 0,
        "total_tokens": sum(r["usage"]["total_tokens"] for r in oks),
        "total_denied": sum(r["denied"] for r in oks),
    }
    out_path = PROJECT_ROOT / "eval" / "results.json"
    out_path.write_text(
        json.dumps({"summary": summary, "results": results}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("\n=== SUMMARY ===")
    print(
        f"pass {passed_n}/{total}  avg_rounds={summary['avg_rounds']}  "
        f"avg_cmds={summary['avg_tool_calls']}  avg_ms={summary['avg_elapsed_ms']}  "
        f"tokens={summary['total_tokens']}  denied={summary['total_denied']}"
    )
    print(f"results: {out_path}")
    print("\n=== MARKDOWN ===")
    print("| 场景 | 结果 | 轮数 | 命令数 | 被拒 | tokens | 耗时 |")
    print("|---|---|---|---|---|---|---|")
    for r in results:
        mark = "PASS" if r["passed"] else "FAIL"
        print(
            f"| {r['id']} | {mark} | {r.get('rounds', '-')} | {r.get('tool_calls', '-')} | "
            f"{r.get('denied', '-')} | {(r.get('usage') or {}).get('total_tokens', '-')} | "
            f"{r.get('elapsed_ms', '-')}ms |"
        )


if __name__ == "__main__":
    main()
