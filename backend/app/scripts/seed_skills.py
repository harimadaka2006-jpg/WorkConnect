
from __future__ import annotations

import argparse
import logging

from dataclasses import dataclass
from collections.abc import Iterable

from sqlalchemy.orm import Session

from app.database.connection import SessionLocal

from app.repositories import SkillRepository

from app.data.skill_catalogue import (
    get_catalogue_entries,
)


logger = logging.getLogger(__name__)


# ========================================
# Seeding result
# ========================================

@dataclass(frozen=True, slots=True)
class SeedResult:

    total: int

    inserted: int

    skipped: int


# ========================================
# Catalogue validation
# ========================================

def validate_catalogue(
    entries: Iterable[tuple[str, str]],
) -> list[tuple[str, str]]:

    validated_entries = []

    seen_names = set()

    for name, category in entries:

        normalized_name = (
            SkillRepository.normalize_name(
                name
            )
        )

        normalized_category = (
            SkillRepository.normalize_category(
                category
            )
        )

        name_key = normalized_name.casefold()

        if name_key in seen_names:

            raise ValueError(
                f"Duplicate catalogue skill: "
                f"{normalized_name}"
            )

        seen_names.add(name_key)

        validated_entries.append(
            (
                normalized_name,
                normalized_category,
            )
        )

    return validated_entries


# ========================================
# Database seeding operation
# ========================================

def seed_skills(
    db: Session,
    *,
    entries: Iterable[
        tuple[str, str]
    ] | None = None,
    dry_run: bool = False,
) -> SeedResult:

    if entries is None:

        entries = get_catalogue_entries()

    # Validate the entire catalogue before
    # performing database writes.

    validated = validate_catalogue(entries)

    repository = SkillRepository(db)

    inserted = 0

    skipped = 0

    for name, category in validated:

        existing_skill = repository.get_by_name(
            name
        )

        if existing_skill is not None:

            skipped += 1

            logger.debug(
                "Skipping existing skill: %s",
                name,
            )

            continue

        if not dry_run:

            repository.create(
                name=name,
                category=category,
            )

        inserted += 1

    return SeedResult(
        total=len(validated),
        inserted=inserted,
        skipped=skipped,
    )


# ========================================
# Command-line interface
# ========================================

def main() -> int:

    parser = argparse.ArgumentParser(
        description=(
            "Seed the Employment Marketplace "
            "skills catalogue."
        )
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help=(
            "Preview changes without "
            "inserting database records."
        ),
    )

    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format=(
            "%(asctime)s | "
            "%(levelname)s | "
            "%(message)s"
        ),
    )

    with SessionLocal() as db:

        try:

            result = seed_skills(
                db,
                dry_run=args.dry_run,
            )

            if args.dry_run:

                db.rollback()

                logger.info(
                    "Dry run completed. "
                    "No changes saved."
                )

                logger.info(
                    "Skills that would be inserted: %s",
                    result.inserted,
                )

            else:

                db.commit()

                logger.info(
                    "Skills catalogue committed."
                )

                logger.info(
                    "New skills inserted: %s",
                    result.inserted,
                )

            logger.info(
                "Total catalogue entries: %s",
                result.total,
            )

            logger.info(
                "Existing skills skipped: %s",
                result.skipped,
            )

            return 0

        except Exception:

            db.rollback()

            logger.exception(
                "Skill seeding failed. "
                "Transaction rolled back."
            )

            return 1


if __name__ == "__main__":

    raise SystemExit(main())
