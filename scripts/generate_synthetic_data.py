"""Generate deterministic CSV fixtures for the local PostgreSQL database."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from multi_agent_ai_data_analyst.data_generation import (
    DEFAULT_SEED,
    build_dataset,
    summarize_dataset,
    validate_dataset,
    write_dataset,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--seed", type=int, default=DEFAULT_SEED, help="Deterministic random seed"
    )
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts/seed_data"))
    parser.add_argument(
        "--force",
        action="store_true",
        help=(
            "Replace generated files with the same names in a non-empty "
            "output directory"
        ),
    )
    args = parser.parse_args()

    dataset = build_dataset(seed=args.seed)
    counts = validate_dataset(dataset)
    summary = summarize_dataset(dataset, seed=args.seed)
    result = write_dataset(dataset, args.output_dir, seed=args.seed, force=args.force)

    print("Synthetic dataset generation completed.")
    print(
        json.dumps(
            {
                "record_counts": counts,
                "q2_vs_q3_2026": summary["q2_vs_q3_2026"],
                "output_dir": result["output_dir"],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
