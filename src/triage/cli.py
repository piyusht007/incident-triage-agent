"""Command line interface: ``triage {ingest,seed-logs,ask,eval,serve-mcp,incidents}``."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from dataclasses import replace
from pathlib import Path

from triage.agent import TriageAgent
from triage.config import Settings
from triage.index import build_index
from triage.llm import get_provider
from triage.logs_db import LogStore, seed_database
from triage.tool_client import LocalToolClient, MCPToolClient
from triage.tools import Toolbox


def _cmd_ingest(args: argparse.Namespace, settings: Settings) -> int:
    manifest = build_index(settings)
    print(
        f"Indexed {manifest['num_chunks']} chunks from {manifest['num_runbooks']} runbooks "
        f"with {manifest['embedder']} -> {settings.index_dir}"
    )
    return 0


def _cmd_seed(args: argparse.Namespace, settings: Settings) -> int:
    counts = seed_database(settings.db_path, seed=args.seed)
    print(f"Seeded {counts['logs']} log rows and {counts['incidents']} incidents -> {settings.db_path}")
    return 0


def _cmd_incidents(args: argparse.Namespace, settings: Settings) -> int:
    for inc in LogStore(settings.db_path).list_incidents(args.status):
        print(f"{inc['id']}  {inc['severity']}  {inc['status']:<8}  {inc['service']:<20}  {inc['title']}")
    return 0


async def _ask(question: str, settings: Settings, use_mcp: bool) -> dict:
    provider = get_provider(settings.llm_provider)
    if use_mcp:
        async with MCPToolClient() as client:
            result = await TriageAgent(provider, client).run(question)
    else:
        result = await TriageAgent(provider, LocalToolClient(Toolbox.from_settings(settings))).run(question)
    return {
        "answer": result.answer,
        "citations": result.citations,
        "tool_trace": result.tool_trace,
        "grounded_ratio": result.grounded_ratio,
    }


def _cmd_ask(args: argparse.Namespace, settings: Settings) -> int:
    if args.provider:
        settings = replace(settings, llm_provider=args.provider)
    out = asyncio.run(_ask(args.question, settings, args.mcp))
    if args.json:
        print(json.dumps(out, indent=2))
        return 0
    print(out["answer"])
    print("\n--- tools called ---")
    for t in out["tool_trace"]:
        print(f"  step {t['step']}: {t['tool']}({json.dumps(t['arguments'])})")
    print(f"--- citations grounded in retrieved context: {out['grounded_ratio']:.0%} ---")
    return 0


def _cmd_eval(args: argparse.Namespace, settings: Settings) -> int:
    from triage.evaluation import GOLDEN_PATH, format_report, run_eval

    provider = get_provider(args.provider or settings.llm_provider)
    judge = get_provider(args.judge) if args.judge else None
    thresholds = {}
    for spec in args.threshold or []:
        name, value = spec.split("=", 1)
        thresholds[name] = float(value)
    report = run_eval(
        settings,
        golden_path=Path(args.golden) if args.golden else GOLDEN_PATH,
        provider=provider,
        judge=judge,
        use_mcp=args.mcp,
        thresholds=thresholds,
        ablation=not args.no_ablation,
        limit=args.limit,
    )
    print(format_report(report, thresholds))
    if args.output:
        Path(args.output).write_text(
            json.dumps(
                {"metrics": report.metrics, "ablation": report.ablation, "per_question": report.per_question}, indent=2
            ),
            encoding="utf-8",
        )
    return 0 if report.passed else 1


def _cmd_serve(args: argparse.Namespace, settings: Settings) -> int:
    from triage.mcp_server import main

    main()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="triage", description="Incident triage RAG + agent")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("ingest", help="chunk runbooks and build the hybrid index").set_defaults(func=_cmd_ingest)

    p = sub.add_parser("seed-logs", help="(re)generate the synthetic SQLite log/incident database")
    p.add_argument("--seed", type=int, default=7)
    p.set_defaults(func=_cmd_seed)

    p = sub.add_parser("incidents", help="list incidents in the synthetic database")
    p.add_argument("--status", choices=["active", "resolved"])
    p.set_defaults(func=_cmd_incidents)

    p = sub.add_parser("ask", help="triage an incident description")
    p.add_argument("question")
    p.add_argument("--provider", help="mock | openai | azure (default: $TRIAGE_LLM_PROVIDER or mock)")
    p.add_argument("--mcp", action="store_true", help="call tools through the MCP server over stdio")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=_cmd_ask)

    p = sub.add_parser("eval", help="run the golden-set evaluation (exit 1 if under thresholds)")
    p.add_argument("--provider")
    p.add_argument("--judge", help="LLM provider to use as judge (e.g. openai); off by default")
    p.add_argument("--mcp", action="store_true")
    p.add_argument("--golden")
    p.add_argument("--limit", type=int)
    p.add_argument("--threshold", action="append", metavar="METRIC=VALUE")
    p.add_argument("--no-ablation", action="store_true")
    p.add_argument("--output", help="write JSON results to this path")
    p.set_defaults(func=_cmd_eval)

    sub.add_parser("serve-mcp", help="run the MCP server over stdio").set_defaults(func=_cmd_serve)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args, Settings.from_env())


if __name__ == "__main__":
    sys.exit(main())
