from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.agents.bidding_agent import BiddingAgent


def main() -> None:
    parser = argparse.ArgumentParser(description="End-to-end bidding workflow (parse -> analyze -> retrieve -> generate -> optimize).")
    parser.add_argument("file", type=str, help="Path to tender file (.pdf/.docx)")
    parser.add_argument("--query", type=str, default="", help="Retrieval query override (optional)")
    parser.add_argument("--filters", type=str, default="", help="Retrieval filters as JSON (optional)")
    parser.add_argument("--k", type=int, default=0, help="Top-k retrieval (optional)")
    parser.add_argument("--no-optimize", action="store_true", help="Disable optimization step")
    parser.add_argument("--out", type=str, default="", help="Output directory (optional)")
    args = parser.parse_args()

    retrieval_filters = json.loads(args.filters) if args.filters else None
    k = args.k if args.k > 0 else None

    agent = BiddingAgent()
    result = agent.run_end_to_end(
        file_path=args.file,
        retrieval_query=args.query or None,
        retrieval_filters=retrieval_filters,
        k=k,
        enable_optimization=not args.no_optimize,
    )

    out_dir = Path(args.out).expanduser().resolve() if args.out else Path.cwd()
    out_dir.mkdir(parents=True, exist_ok=True)

    # 保存主要产物
    proposal_path = out_dir / "proposal_draft.md"
    proposal_path.write_text(result.proposal.proposal_draft, encoding="utf-8")

    analysis_path = out_dir / "project_analysis.json"
    analysis_payload = result.analysis.parsed_json or {"raw_text": result.analysis.raw_text}
    analysis_path.write_text(json.dumps(analysis_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    cases_path = out_dir / "retrieved_cases.json"
    cases_payload = [
        {
            "id": c.result.id,
            "distance": c.result.distance,
            "metadata": c.result.metadata,
            "winning_factors": c.winning_factors,
        }
        for c in result.retrieved_cases
    ]
    cases_path.write_text(json.dumps(cases_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    if result.optimization:
        opt_path = out_dir / "optimization_advice.md"
        opt_path.write_text(result.optimization.advice, encoding="utf-8")

    print(str(out_dir))


if __name__ == "__main__":
    main()


