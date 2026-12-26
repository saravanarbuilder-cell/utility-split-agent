"""Fetch/parse a utility bill and split it across tenants — end to end.

    python cli.py bills/may_water.pdf                 # parse a local PDF, then split
    python cli.py --fetch example                     # download from a provider, parse, split
    python cli.py --amount 247.86                     # skip the LLM; split a known total
    python cli.py --list-providers                    # show registered fetchers

--fetch downloads the latest bill (needs the provider's login in .env), then
parses it. The PDF path uses the LLM parser (needs ANTHROPIC_API_KEY in .env).
The --amount form does the split only and needs no credentials.
"""
import argparse
import json
import sys
from pathlib import Path

import yaml
from yaml.constructor import ConstructorError

from splitter.engine import split_bill
from splitter.output import format_split_csv, format_split_table, split_result_payload


class _UniqueKeyLoader(yaml.SafeLoader):
    """Safe YAML loader that rejects silently overwritten config keys."""


def _construct_unique_mapping(loader, node, deep=False):
    loader.flatten_mapping(node)
    mapping = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        try:
            duplicate = key in mapping
        except TypeError as e:
            raise ConstructorError(
                "while constructing a mapping",
                node.start_mark,
                "found an unhashable key",
                key_node.start_mark,
            ) from e
        if duplicate:
            raise ConstructorError(
                "while constructing a mapping",
                node.start_mark,
                f"found duplicate key ({key})",
                key_node.start_mark,
            )
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


_UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _construct_unique_mapping,
)


def _resolve_config(explicit: str | None) -> Path:
    if explicit:
        return Path(explicit).expanduser()
    # Prefer your real (gitignored) config; fall back to the committed example.
    real = Path("config/tenants.yaml")
    return real if real.exists() else Path("config/tenants.example.yaml")


def _load_config(path: Path) -> dict:
    try:
        config = yaml.load(path.read_text(encoding="utf-8"), Loader=_UniqueKeyLoader)
    except UnicodeDecodeError as e:
        raise ValueError(f"could not decode config {path} as UTF-8") from e
    except OSError as e:
        raise ValueError(f"could not read config {path}: {e}") from e
    except yaml.YAMLError as e:
        raise ValueError(f"invalid YAML in config: {e}") from e
    if not isinstance(config, dict):
        raise ValueError("config must be a YAML mapping")
    return config


def _print_bill(bill) -> None:
    print("\nParsed bill")
    print(f"  amount:        ${bill.amount}")
    period = "—"
    if bill.service_period_start or bill.service_period_end:
        period = f"{bill.service_period_start or '?'} → {bill.service_period_end or '?'}"
        if bill.service_days is not None:
            period += f"  ({bill.service_days} days)"
    print(f"  service period: {period}")
    print(f"  meter reading:  {bill.meter_reading if bill.meter_reading is not None else '—'}")
    if bill.notes:
        print(f"  notes:          {bill.notes}")


def _print_split(result) -> None:
    print(f"\n{format_split_table(result)}\n")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        prog="cli.py",
        description="Parse a utility bill PDF and split it across tenants.",
    )
    p.add_argument("pdf", nargs="?", help="path to the bill PDF (parsed via the LLM)")
    p.add_argument("--fetch", metavar="PROVIDER", help="download the latest bill from a provider, then parse it")
    p.add_argument("--amount", help="split this total instead of parsing a PDF (no credentials needed)")
    p.add_argument("--config", help="tenant config YAML (default: config/tenants.yaml, else the example)")
    p.add_argument("--model", default="claude-opus-4-8", help="model for PDF extraction")
    p.add_argument("--download-dir", default="downloads", help="where fetched bills are saved (default: downloads/)")
    p.add_argument("--headful", action="store_true", help="show the browser during --fetch (default: headless)")
    p.add_argument("--json", action="store_true", help="print split results as JSON instead of a table")
    p.add_argument("--csv", action="store_true", help="print split results as CSV instead of a table")
    p.add_argument("--list-providers", action="store_true", help="list registered fetchers and exit")
    p.add_argument(
        "--describe-provider",
        metavar="PROVIDER",
        help="show a provider's selector expectations without credentials or browser access",
    )
    args = p.parse_args(argv)

    if args.list_providers:
        from fetchers import available

        print("Available providers:", ", ".join(available()) or "(none)")
        return 0

    if args.describe_provider:
        from fetchers import get_fetcher_class

        try:
            fetcher_class = get_fetcher_class(args.describe_provider)
        except KeyError as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
        print(f"Provider: {fetcher_class.name}")
        print(f"Credential prefix: {fetcher_class.env_prefix}")
        print("Dry run only: no credentials loaded, browser launched, or network request made.")
        print("Selector expectations:")
        if not fetcher_class.selector_expectations:
            print("  (none recorded)")
        for expectation in fetcher_class.selector_expectations:
            print(
                f"  {expectation.stage}: {expectation.locator}"
                f" — {expectation.purpose}"
            )
        return 0

    sources = [bool(args.pdf), bool(args.fetch), bool(args.amount)]
    if sum(sources) != 1:
        p.error("provide exactly one of: a PDF path, --fetch PROVIDER, or --amount")
    if args.json and args.csv:
        p.error("choose only one output format: --json or --csv")

    config_path = _resolve_config(args.config)
    if not config_path.exists():
        print(f"error: config not found: {config_path}", file=sys.stderr)
        return 2
    try:
        config = _load_config(config_path)
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    if not (args.json or args.csv):
        print(f"Config: {config_path}")

    if args.amount:
        total = args.amount
    else:
        if args.fetch:
            # Fetch the latest bill from the provider portal (needs login in .env).
            from fetchers import get_fetcher_class

            try:
                fetcher = get_fetcher_class(args.fetch).from_env(
                    download_dir=args.download_dir, headless=not args.headful
                )
                if not (args.json or args.csv):
                    print(f"Fetching latest bill from '{args.fetch}'...")
                pdf_path = fetcher.fetch_latest_bill()
                if not (args.json or args.csv):
                    print(f"Downloaded: {pdf_path}")
            except (KeyError, ValueError) as e:  # unknown provider / missing creds
                print(f"error: {e}", file=sys.stderr)
                return 2
            except Exception as e:  # browser/login/download failure
                print(f"error: could not fetch bill: {e}", file=sys.stderr)
                return 1
        else:
            pdf_path = Path(args.pdf).expanduser()
            if not pdf_path.exists():
                print(f"error: PDF not found: {pdf_path}", file=sys.stderr)
                return 2
            if not pdf_path.is_file():
                print(f"error: PDF path is not a file: {pdf_path}", file=sys.stderr)
                return 2

        # Imported lazily so --amount and --help don't require the anthropic SDK.
        from parser import parse_bill

        try:
            bill = parse_bill(pdf_path, model=args.model)
        except Exception as e:  # SDK/auth/network errors or validation ValueError
            print(f"error: could not parse bill: {e}", file=sys.stderr)
            return 1
        if not (args.json or args.csv):
            _print_bill(bill)
        total = bill.amount

    try:
        result = split_bill(total, config)
    except ValueError as e:
        print(f"error: could not split bill: {e}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(split_result_payload(result, str(config_path)), indent=2))
    elif args.csv:
        print(format_split_csv(result))
    else:
        _print_split(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
