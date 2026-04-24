"""Golden dataset chain-of-custody audit tool (ralplan v3 B7).

Sprint-1 TODO: implement --verify-hashes and --verify-custody.
See: .omc/plans/initial_plan_v3.md §B7, agent_정의서.md §12.1
"""

from __future__ import annotations

import argparse
import logging
import sys

logger = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="golden_audit",
        description=(
            "Audit the Golden evaluation dataset for chain-of-custody violations.\n"
            "Runs quarterly (ralplan v3 B7) and in CI on Golden dataset changes."
        ),
    )
    parser.add_argument(
        "--dir",
        default="data/golden",
        metavar="PATH",
        help="Root directory of the Golden dataset (default: data/golden)",
    )
    parser.add_argument(
        "--verify-hashes",
        action="store_true",
        help=(
            "Recompute SHA-256 of each entry's canonical JSON and compare "
            "against the stored sha256 field. Exit non-zero on any mismatch."
        ),
    )
    parser.add_argument(
        "--verify-custody",
        action="store_true",
        help=(
            "Verify chain-of-custody rules: author != reviewer, "
            "approved_at present, forbidden_fields_touched consistent with "
            "configs/excluded_fields.yaml (agent_정의서.md §12.1)."
        ),
    )
    return parser


def verify_hashes(golden_dir: str) -> None:
    # Sprint-1 TODO (ralplan v3 B7): walk golden_dir, load each *.json entry,
    # recompute sha256(canonical JSON), compare with stored entry["sha256"].
    # Raise SystemExit(1) if any mismatch is found.
    raise NotImplementedError(
        "verify_hashes is not yet implemented. "
        "Scheduled for Sprint 1 — see ralplan v3 B7 and agent_정의서.md §12.1."
    )


def verify_custody(golden_dir: str) -> None:
    # Sprint-1 TODO (ralplan v3 B7): walk golden_dir, validate:
    #   - entry["author"] != entry["reviewer"]
    #   - entry["approved_at"] is a valid ISO 8601 datetime
    #   - entry["forbidden_fields_touched"] ⊆ configs/excluded_fields.yaml
    #   - all required schema fields present (validate against data/golden/schema.json)
    # Raise SystemExit(1) on first violation (log all violations before exit).
    raise NotImplementedError(
        "verify_custody is not yet implemented. "
        "Scheduled for Sprint 1 — see ralplan v3 B7 and agent_정의서.md §12.1."
    )


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.verify_hashes and not args.verify_custody:
        parser.print_help()
        sys.exit(0)

    errors: list[str] = []

    if args.verify_hashes:
        try:
            verify_hashes(args.dir)
        except NotImplementedError as exc:
            logger.warning("STUB: %s", exc)
            errors.append(str(exc))

    if args.verify_custody:
        try:
            verify_custody(args.dir)
        except NotImplementedError as exc:
            logger.warning("STUB: %s", exc)
            errors.append(str(exc))

    if errors:
        logger.error("%d audit check(s) are not yet implemented.", len(errors))
        sys.exit(2)


if __name__ == "__main__":
    main()
