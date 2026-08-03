"""Command-line entrypoint: `python -m aivisibility.cli run [--label ...] [--dry-run]`"""

from __future__ import annotations

import argparse
import logging

from dotenv import load_dotenv

from . import config_loader, runner


def _dry_run() -> None:
    brands = config_loader.load_brands()
    prompts = config_loader.load_prompts()
    active = config_loader.get_active_providers()
    skipped = config_loader.skipped_providers()
    print(f"{len(brands)} brands, {len(prompts)} prompts loaded from config/")
    print(f"active providers: {list(active.keys()) or 'none'}")
    print(f"skipped providers (no API key set): {skipped or 'none'}")


def main(argv: list[str] | None = None) -> None:
    load_dotenv()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    parser = argparse.ArgumentParser(prog="aivisibility", description="Run the AI visibility prompt panel.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Run the prompt panel against all active providers.")
    run_parser.add_argument("--label", default=None, help="Optional label to attach to this run.")
    run_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Load config and report which providers are active, without calling any APIs.",
    )

    reanalyze_parser = subparsers.add_parser(
        "reanalyze",
        help="Recompute mentions/citations/sentiment for already-stored responses, "
        "without re-querying provider APIs (use after fixing analysis logic).",
    )
    reanalyze_parser.add_argument(
        "--run-id", type=int, default=None, help="Only reanalyze responses from this run (default: all runs)."
    )

    args = parser.parse_args(argv)

    if args.command == "run":
        if args.dry_run:
            _dry_run()
        else:
            run_id = runner.run(label=args.label)
            print(f"run {run_id} complete")
    elif args.command == "reanalyze":
        count = runner.reanalyze(run_id=args.run_id)
        print(f"reanalyzed {count} responses")


if __name__ == "__main__":
    main()
