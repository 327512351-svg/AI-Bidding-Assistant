from __future__ import annotations

import argparse
import json

from src.knowledge_base.retrieval import KnowledgeRetriever
from src.utils.metadata import normalize_filters


def main() -> None:
    parser = argparse.ArgumentParser(description="Query the local vector knowledge base (Chroma).")
    parser.add_argument("query", type=str, help="Search query")
    parser.add_argument("--k", type=int, default=5, help="Top-k results")
    parser.add_argument("--filters", type=str, default="", help="Where filters as JSON (optional)")
    args = parser.parse_args()

    filters = json.loads(args.filters) if args.filters else None
    if isinstance(filters, dict):
        filters = normalize_filters(filters)
    retriever = KnowledgeRetriever()
    cases = retriever.retrieve(args.query, k=args.k, filters=filters)

    payload = [
        {
            "id": c.result.id,
            "distance": c.result.distance,
            "metadata": c.result.metadata,
            "winning_factors": c.winning_factors,
            "text_preview": c.result.text[:400],
        }
        for c in cases
    ]
    print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()


