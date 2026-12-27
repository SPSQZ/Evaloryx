from __future__ import annotations

import asyncio
import json
import sys

from app.citations import build_validated_permalink, inclusive_to_half_open
from app.core.models import JobRequest
from app.demo.citation_case_study import run_citation_case_study
from app.services.analyzer import RepositoryAnalyzer


async def main() -> None:
    print("=== 1. Controlled Citation Case Study (Illustrative Fictional Fixture) ===")
    case_report = await run_citation_case_study()
    print(f"Illustrative: {case_report.illustrative}")
    print("Discoveries:")
    for d in case_report.discoveries:
        print(f"  - [{d.kind}] Candidate {d.candidate_id}: {d.reason} (sources={d.sources})")
    print("Interfaces:")
    for iface in case_report.interfaces:
        print(f"  - {iface.from_} -> {iface.to} [{iface.state}]: {iface.change}")

    sample_start, sample_end = 18, 23
    z_start, z_stop = inclusive_to_half_open(sample_start, sample_end)
    print(f"Range adaptation check: inclusive [{sample_start}, {sample_end}] -> half-open [{z_start}, {z_stop})")
    real_link = build_validated_permalink(
        "tiangolo/fastapi",
        "d8d9102f8b1f4c76b60932f7d4d2c7d7b8c4f1a0",
        "fastapi/routing.py",
        sample_start,
        sample_end,
    )
    print(f"Sample validated permalink: {real_link}")

    if "--live" in sys.argv:
        repo = sys.argv[sys.argv.index("--live") + 1] if len(sys.argv) > sys.argv.index("--live") + 1 else "pallets/click"
        print(f"\n=== 2. Live Read-Only GitHub Analysis ({repo}) ===")
        analyzer = RepositoryAnalyzer()

        async def _progress(status: str, stage: str, msg: str, scope: str | None = None) -> None:
            print(f"  [{status}:{stage}:{scope or '-'}] {msg}")

        req = JobRequest(
            query="Find Python function definitions and inspect decorator or async handling.",
            required=["Process supplied source text locally without uploading it."],
            preferred=["Prefer the Python standard library."],
            repositories=[repo],
        )
        live_report = await analyzer.run(req, _progress)
        print(json.dumps(live_report.model_dump(by_alias=True), indent=2)[:2500])


if __name__ == "__main__":
    asyncio.run(main())
