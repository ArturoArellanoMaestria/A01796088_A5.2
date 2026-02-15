# pylint: disable=invalid-name
"""
computeSales.py

Compute the total cost for a sales record using a product price catalogue.

Usage:
    python computeSales.py priceCatalogue.json salesRecord.json

Notes:
- Outputs a human-readable summary to the console and to SalesResults.txt.
- Unknown products or invalid records are reported to stderr and skipped.
- The program continues execution when invalid data is found.
- PEP 8 compliant and designed to pass flake8/pylint checks.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional


OUTPUT_FILENAME = "SalesResults.txt"
MONEY_QUANTIZE = Decimal("0.01")
RUN_SEPARATOR = "\n\n" + ("=" * 60) + "\n\n"


@dataclass(frozen=True)
class SaleLine:
    """A single sale line item."""
    product: str
    quantity: Decimal


@dataclass(frozen=True)
class ParsedSales:
    """Parsed sales and parsing diagnostics."""
    lines: List[SaleLine]
    invalid_records: int
    skipped_records: int
    total_records: int


@dataclass(frozen=True)
class TotalResult:
    """Total computation result and diagnostics."""
    total: Decimal
    used_lines: int
    unknown_products: int


@dataclass(frozen=True)
class RunStats:
    """Execution statistics for a run."""
    sales_records_total: int
    sales_records_used: int
    sales_records_skipped: int
    unknown_products: int
    invalid_records: int


def parse_args(argv: List[str]) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        description=(
            "Compute total sales cost using a price catalogue (JSON) "
            "and a sales record (JSON)."
        )
    )
    parser.add_argument(
        "price_catalogue",
        help="Path to the product price catalogue JSON file.",
    )
    parser.add_argument(
        "sales_record",
        help="Path to the sales record JSON file.",
    )
    return parser.parse_args(argv)


def to_decimal(value: Any, context: str) -> Optional[Decimal]:
    """Convert a numeric-like value to Decimal safely."""
    if isinstance(value, bool) or value is None:
        return None

    if isinstance(value, (int, float, Decimal)):
        try:
            return Decimal(str(value))
        except (InvalidOperation, ValueError):
            msg = f"[ERROR] Invalid numeric value for {context}: {value}"
            print(msg, file=sys.stderr)
            return None

    if isinstance(value, str):
        try:
            return Decimal(value.strip())
        except (InvalidOperation, ValueError):
            msg = f"[ERROR] Invalid numeric string for {context}: {value}"
            print(msg, file=sys.stderr)
            return None

    return None


def load_json(path: Path) -> Any:
    """Load JSON from disk."""
    try:
        with path.open("r", encoding="utf-8") as file:
            return json.load(file)
    except FileNotFoundError:
        msg = f"[FATAL] File not found: {path}"
        print(msg, file=sys.stderr)
        raise
    except PermissionError:
        msg = f"[FATAL] Permission denied reading: {path}"
        print(msg, file=sys.stderr)
        raise
    except json.JSONDecodeError as exc:
        msg = f"[FATAL] Invalid JSON in {path}: {exc}"
        print(msg, file=sys.stderr)
        raise
    except OSError as exc:
        msg = f"[FATAL] OS error reading {path}: {exc}"
        print(msg, file=sys.stderr)
        raise


def build_price_map(catalogue_data: Any) -> Dict[str, Decimal]:
    """
    Build a dict mapping product title to price.
    Skips invalid catalogue entries but continues processing.
    """
    prices: Dict[str, Decimal] = {}

    if not isinstance(catalogue_data, list):
        raise TypeError(
            "Price catalogue JSON must be a list of product objects."
        )

    for idx, item in enumerate(catalogue_data):
        if not isinstance(item, dict):
            msg = (
                f"[ERROR] Catalogue record #{idx} is not an object; "
                "skipping."
            )
            print(msg, file=sys.stderr)
            continue

        title = item.get("title")
        price_raw = item.get("price")

        if not isinstance(title, str) or not title.strip():
            msg = (
                f"[ERROR] Catalogue record #{idx} missing/invalid "
                "'title'; skipping."
            )
            print(msg, file=sys.stderr)
            continue

        context = (
            "catalogue.price for "
            f"'{title}'"
        )
        price = to_decimal(price_raw, context=context)
        if price is None:
            msg = (
                f"[ERROR] Catalogue record #{idx} has invalid 'price' "
                f"for '{title}'; skipping."
            )
            print(msg, file=sys.stderr)
            continue

        prices[title] = price

    return prices


def parse_sales_lines(sales_data: Any) -> ParsedSales:
    """Parse sales JSON into SaleLine objects; continue on invalid records."""
    if not isinstance(sales_data, list):
        raise TypeError("Sales record JSON must be a list of sale objects.")

    lines: List[SaleLine] = []
    invalid_records = 0
    skipped_records = 0

    for idx, item in enumerate(sales_data):
        if not isinstance(item, dict):
            invalid_records += 1
            skipped_records += 1
            msg = (
                f"[ERROR] Sales record #{idx} is not an object; "
                "skipping."
            )
            print(msg, file=sys.stderr)
            continue

        product = item.get("Product")
        quantity_raw = item.get("Quantity")

        if not isinstance(product, str) or not product.strip():
            invalid_records += 1
            skipped_records += 1
            msg = (
                f"[ERROR] Sales record #{idx} missing/invalid 'Product'; "
                "skipping."
            )
            print(msg, file=sys.stderr)
            continue

        context = (
            "sales.Quantity for "
            f"'{product}'"
        )
        quantity = to_decimal(quantity_raw, context=context)
        if quantity is None:
            invalid_records += 1
            skipped_records += 1
            msg = (
                f"[ERROR] Sales record #{idx} invalid 'Quantity' for "
                f"'{product}'; skipping."
            )
            print(msg, file=sys.stderr)
            continue

        lines.append(SaleLine(product=product, quantity=quantity))

    return ParsedSales(
        lines=lines,
        invalid_records=invalid_records,
        skipped_records=skipped_records,
        total_records=len(sales_data),
    )


def compute_total(
    price_map: Dict[str, Decimal],
    sale_lines: Iterable[SaleLine],
) -> TotalResult:
    """Compute total from sale lines; report and skip unknown products."""
    total = Decimal("0")
    used = 0
    unknown_products = 0

    for line in sale_lines:
        price = price_map.get(line.product)
        if price is None:
            unknown_products += 1
            msg = (
                "[ERROR] Unknown product in sales record: "
                f"'{line.product}' (skipping line)."
            )
            print(msg, file=sys.stderr)
            continue

        total += price * line.quantity
        used += 1

    return TotalResult(
        total=total,
        used_lines=used,
        unknown_products=unknown_products,
    )


def resolve_output_path() -> Path:
    """
    Prefer writing to a 'results' directory at repo root (one level above
    'source'), if it exists. Otherwise write to current working directory.
    """
    script_dir = Path(__file__).resolve().parent
    repo_root = script_dir.parent
    results_dir = repo_root / "results"
    if results_dir.is_dir():
        return results_dir / OUTPUT_FILENAME
    return Path.cwd() / OUTPUT_FILENAME


def format_report(
    total: Decimal,
    stats: RunStats,
    price_path: Path,
    sales_path: Path,
    elapsed_seconds: float,
) -> str:
    """Create a human-readable report."""
    total_rounded = total.quantize(MONEY_QUANTIZE, rounding=ROUND_HALF_UP)
    elapsed_str = f"{elapsed_seconds:.6f} seconds"

    lines = [
        "SALES COMPUTATION RESULTS",
        "-------------------------",
        f"Price catalogue: {price_path}",
        f"Sales record:    {sales_path}",
        "",
        f"Total: {total_rounded}",
        "",
        "Processing summary:",
        f"- Sales records read:     {stats.sales_records_total}",
        f"- Sales lines used:       {stats.sales_records_used}",
        f"- Sales lines skipped:    {stats.sales_records_skipped}",
        f"- Unknown products:       {stats.unknown_products}",
        f"- Invalid records:        {stats.invalid_records}",
        "",
        f"Elapsed time: {elapsed_str}",
    ]
    return "\n".join(lines)


def build_stats(parsed: ParsedSales, totals: TotalResult) -> RunStats:
    """Build run statistics with consistent counting."""
    skipped = parsed.total_records - totals.used_lines
    skipped = max(skipped, 0)
    skipped = max(skipped, parsed.skipped_records)

    return RunStats(
        sales_records_total=parsed.total_records,
        sales_records_used=totals.used_lines,
        sales_records_skipped=skipped,
        unknown_products=totals.unknown_products,
        invalid_records=parsed.invalid_records,
    )


def append_report_to_file(output_path: Path, report: str) -> None:
    """Append the report to the output file, separating runs."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    needs_separator = output_path.exists() and output_path.stat().st_size > 0

    with output_path.open("a", encoding="utf-8") as file:
        if needs_separator:
            file.write(RUN_SEPARATOR)
        file.write(report + "\n")


def generate_report(price_path: Path, sales_path: Path) -> str:
    """Load inputs, compute total, and return a formatted report."""
    start_time = time.perf_counter()

    catalogue_data = load_json(price_path)
    sales_data = load_json(sales_path)

    price_map = build_price_map(catalogue_data)
    parsed_sales = parse_sales_lines(sales_data)
    totals = compute_total(price_map, parsed_sales.lines)

    elapsed = time.perf_counter() - start_time
    stats = build_stats(parsed_sales, totals)

    return format_report(
        total=totals.total,
        stats=stats,
        price_path=price_path,
        sales_path=sales_path,
        elapsed_seconds=elapsed,
    )


def main() -> int:
    """Main entry point."""
    args = parse_args(sys.argv[1:])
    price_path = Path(args.price_catalogue).expanduser().resolve()
    sales_path = Path(args.sales_record).expanduser().resolve()

    try:
        report = generate_report(price_path, sales_path)
    except (OSError, json.JSONDecodeError, TypeError):
        return 1

    output_path = resolve_output_path()
    try:
        append_report_to_file(output_path, report)
    except OSError as exc:
        msg = f"[FATAL] Could not write output file {output_path}: {exc}"
        print(msg, file=sys.stderr)
        return 1

    print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
