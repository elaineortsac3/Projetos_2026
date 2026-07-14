"""Normaliza um lote JSON sem realizar leitura ou gravação de Excel."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from sanitizers import load_config, sanitize_record


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("input_json", type=Path)
    parser.add_argument("output_json", type=Path)
    parser.add_argument("--config", type=Path, default=Path(__file__).with_name("schema_rules.json"))
    args = parser.parse_args()

    config = load_config(args.config)
    with args.input_json.open("r", encoding="utf-8") as handle:
        rows = json.load(handle)

    invalid = config["invalid_token"]
    results = []
    invalid_counts = {output: 0 for output in config["sanitized_columns"].values()}
    for record in rows:
        sanitized = sanitize_record(record, config)
        for output, value in sanitized.items():
            if value == invalid:
                invalid_counts[output] += 1
        results.append(sanitized)

    payload = {"rows": results, "invalid_counts": invalid_counts, "row_count": len(results)}
    with args.output_json.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
