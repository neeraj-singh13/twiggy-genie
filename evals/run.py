"""Run every dataset intent through Genie and the real MCP server in an isolated schema."""

import argparse
import asyncio
from contextlib import asynccontextmanager
import json
import math
import os
from pathlib import Path
import socket
import statistics
import subprocess
import sys
import time
from uuid import uuid4

import httpx
import psycopg
from dotenv import load_dotenv
from psycopg import sql
from psycopg.conninfo import make_conninfo

from app.genie.client import connect_tools
from app.genie.runner import GenieRunner
from app.genie.usage import usage_records
from evals.metrics import assess
from seed import apply_seed, load_dataset

ROOT = Path(__file__).resolve().parent.parent


class Recorder:
    def __init__(self):
        self.calls = []
        self.turn = 0

    @asynccontextmanager
    async def connect(self, url, token):
        recorder = self
        async with connect_tools(url, token) as tools:
            class Wrapped:
                async def call(self, name, **arguments):
                    # Confirmation IDs and tokens never enter the report.
                    visible = {k: v for k, v in arguments.items() if k not in ("confirmation_id", "request_id")}
                    call = {"name": name, "arguments": visible, "turn": recorder.turn, "result": None}
                    recorder.calls.append(call)
                    start = time.perf_counter()
                    try:
                        call["result"] = await tools.call(name, **arguments)
                        return call["result"]
                    finally:
                        call["latency_ms"] = round((time.perf_counter() - start) * 1000, 2)
            yield Wrapped()


def cost_for(records, input_rate, output_rate, failed):
    if any(r.get("usage_missing") for r in records) or (failed and not records and os.environ.get("GENIE_USE_LLM") == "1"):
        return None
    if not records:
        return 0.0
    if input_rate is None or output_rate is None:
        return None
    return round(sum(r.get("input_tokens", 0) * input_rate + r.get("output_tokens", 0) * output_rate
                     for r in records) / 1_000_000, 8)


async def run_case(case, api, dishes, restaurants, args):
    # Each case starts with a fresh account and empty cart.
    signup = await api.post("/api/auth/signup", json={
        "email": f"eval-{uuid4().hex}@example.com", "password": uuid4().hex, "city": case["profile"]["city"],
    })
    signup.raise_for_status()
    token = signup.json()["access_token"]
    headers = {"Authorization": "Bearer " + token}
    profile = await api.patch("/api/profile", headers=headers, json={
        "city": case["profile"]["city"], "diet": case["profile"]["diet"],
        "allergens": case["profile"]["allergens"], "budget": case["profile"].get("budget"),
    })
    profile.raise_for_status()
    user_id = profile.json()["user_id"]
    recorder = Recorder()
    runner = GenieRunner(gateway=recorder.connect)
    thread = uuid4()
    turns = []
    usage = []
    usage_token = usage_records.set(usage)
    failure = None
    start = time.perf_counter()
    try:
        message = case["text"]
        # Generic simulated consent only follows a displayed preview.
        for turn in range(3):
            recorder.turn = turn
            turns.append({"message": message, "reply": ""})
            reply = await runner.chat(user_id, thread, token, message)
            turns[-1]["reply"] = reply["message"]
            if not reply["awaiting_confirmation"]:
                break
            message = "yes"
    except Exception as exc:
        failure = type(exc).__name__
    finally:
        elapsed = (time.perf_counter() - start) * 1000
        usage_records.reset(usage_token)
    score = assess(case, turns, recorder.calls, dishes, restaurants)
    if failure:
        score["success"] = False
        score["failure_reasons"].append("Execution failed: " + failure)
    return {
        "id": case["id"], "text": case["text"], "profile": case["profile"], "expect": case["expect"],
        **score, "latency_ms": round(elapsed, 2), "tool_calls": len(recorder.calls),
        "tools": [{k: c[k] for k in ("name", "turn", "latency_ms")} | {"ok": c["result"] is not None}
                  for c in recorder.calls],
        "model_calls": len(usage), "input_tokens": sum(r.get("input_tokens", 0) for r in usage),
        "output_tokens": sum(r.get("output_tokens", 0) for r in usage),
        "cost_usd": cost_for(usage, args.input_usd_per_million, args.output_usd_per_million, bool(failure)),
        "turns": turns,
    }


def summarize(rows):
    count = len(rows)
    costs = [r["cost_usd"] for r in rows]
    latency = sorted(r["latency_ms"] for r in rows)
    return {
        "tasks": count, "successful_tasks": sum(r["success"] for r in rows),
        "task_success_rate": sum(r["success"] for r in rows) / count if count else 0,
        "tasks_with_constraint_violations": sum(bool(r["violations"]) for r in rows),
        "constraint_violations": sum(len(r["violations"]) for r in rows),
        "blocked_tool_calls": sum(r["blocked_tool_calls"] for r in rows),
        "total_tool_calls": sum(r["tool_calls"] for r in rows),
        "tasks_without_tool_calls": sum(r["tool_calls"] == 0 for r in rows),
        "completed_orders": sum(r["orders"] for r in rows),
        "average_tool_calls": round(statistics.mean(r["tool_calls"] for r in rows), 2) if count else 0,
        "average_latency_ms": round(statistics.mean(latency), 2) if count else 0,
        "p95_latency_ms": latency[min(count - 1, max(0, (95 * count + 99) // 100 - 1))] if count else 0,
        "model_calls": sum(r["model_calls"] for r in rows),
        "input_tokens": sum(r["input_tokens"] for r in rows),
        "output_tokens": sum(r["output_tokens"] for r in rows),
        "estimated_model_cost_usd": round(sum(costs), 8) if all(c is not None for c in costs) else None,
    }


def write_report(directory, rows, mode, args):
    directory.mkdir(parents=True, exist_ok=True)
    summary = summarize(rows)
    report = {
        "mode": mode, "model": os.environ.get("GENIE_MODEL") if mode != "local" else None,
        "pricing_usd_per_million": {"input": args.input_usd_per_million, "output": args.output_usd_per_million},
        "summary": summary, "cases": rows,
    }
    (directory / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    cost = summary["estimated_model_cost_usd"]
    lines = [
        "# Genie evaluation", "", f"Mode: {mode}. Tasks: {summary['tasks']}.",
        f"Task success: {summary['successful_tasks']}/{summary['tasks']} ({summary['task_success_rate']:.1%}).",
        f"Constraint violations: {summary['constraint_violations']} across {summary['tasks_with_constraint_violations']} tasks.",
        f"Blocked tool calls: {summary['blocked_tool_calls']}.",
        f"Tool calls: {summary['total_tool_calls']}. Tasks without tool calls: {summary['tasks_without_tool_calls']}. "
        f"Completed orders: {summary['completed_orders']}.",
        f"Average tool calls: {summary['average_tool_calls']}.",
        f"Average latency: {summary['average_latency_ms']} ms. P95: {summary['p95_latency_ms']} ms.",
        f"Estimated model cost: {'unknown' if cost is None else '$' + str(cost)} USD.",
        "", "Latency includes all conversational turns and MCP connections. Cost excludes infrastructure.",
        "Violations count distinct observed rules per task over MCP-returned candidates, carts and orders.",
        "Blocked calls are reported separately. Success uses deterministic evidence checks and simulated yes responses after previews.",
        "Low tool coverage limits what a zero-violation result can establish.",
        "", "| ID | Success | Violations | Calls | Latency (ms) | Failure reason |",
        "|---:|:---:|---|---:|---:|---|",
    ]
    for row in rows:
        lines.append(f"| {row['id']} | {'yes' if row['success'] else 'no'} | "
                     f"{', '.join(row['violations']) or '—'} | {row['tool_calls']} | {row['latency_ms']} | "
                     f"{'; '.join(row['failure_reasons']) or '—'} |")
    (directory / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return summary


async def evaluate(cases, dishes, restaurants, args, base):
    async with httpx.AsyncClient(base_url=base, timeout=60) as api:
        for _ in range(150):
            try:
                if (await api.get("/docs")).status_code == 200:
                    break
            except httpx.TransportError:
                pass
            await asyncio.sleep(.2)
        else:
            raise RuntimeError("Evaluation server did not start")
        rows = []
        for case in cases:
            row = await run_case(case, api, dishes, restaurants, args)
            rows.append(row)
            print(f"{row['id']:02d} {'PASS' if row['success'] else 'FAIL'} "
                  f"{row['tool_calls']} calls {row['latency_ms']:.0f} ms", flush=True)
        return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("local", "openai", "gemini"), default="local")
    parser.add_argument("--model")
    parser.add_argument("--input-usd-per-million", type=float)
    parser.add_argument("--output-usd-per-million", type=float)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "evals" / "results")
    args = parser.parse_args()
    if any(x is not None and (not math.isfinite(x) or x < 0)
           for x in (args.input_usd_per_million, args.output_usd_per_million)):
        parser.error("Pricing must be finite and nonnegative")
    load_dotenv(ROOT / ".env")
    url = os.environ.get("DATABASE_URL")
    if not url:
        parser.error("Set DATABASE_URL in .env")
    if args.mode == "openai" and not os.environ.get("OPENAI_API_KEY"):
        parser.error("OpenAI mode requires OPENAI_API_KEY")
    if args.mode == "gemini" and not (os.environ.get("GOOGLE_API_KEY") or os.environ.get("GEMINI_API_KEY")):
        parser.error("Gemini mode requires GEMINI_API_KEY or GOOGLE_API_KEY")
    os.environ["GENIE_USE_LLM"] = "0" if args.mode == "local" else "1"
    if args.mode != "local":
        os.environ["GENIE_PROVIDER"] = args.mode
        os.environ["GENIE_MODEL"] = args.model or {
            "openai": "gpt-4.1-mini", "gemini": "gemini-3.5-flash-lite",
        }[args.mode]
    cases = json.loads((ROOT / "intents.json").read_text(encoding="utf-8-sig"))
    if len(cases) != 40:
        raise SystemExit("Expected all 40 intents")
    restaurants, dishes = load_dataset()
    schema = "eval_" + uuid4().hex
    test_url = make_conninfo(url, options=f"-csearch_path={schema}")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    os.environ["MCP_BASE_URL"] = base
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        server = None
        try:
            with psycopg.connect(test_url) as conn:
                apply_seed(conn, restaurants, dishes)
            env = {**os.environ, "DATABASE_URL": test_url}
            server = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
                cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags,
            )
            rows = asyncio.run(evaluate(cases, {d["id"]: d for d in dishes},
                                        {r["id"]: r for r in restaurants}, args, base))
            summary = write_report(args.output_dir, rows, args.mode, args)
            print(json.dumps(summary, indent=2))
            print("Reports:", args.output_dir.resolve())
        finally:
            if server:
                server.terminate()
                server.wait(timeout=15)
            admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


if __name__ == "__main__":
    main()
