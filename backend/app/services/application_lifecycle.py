
from types import MappingProxyType

from app.services.exceptions import (
    ApplicationInvalidTransitionError,
)


EMPLOYER_TRANSITIONS = MappingProxyType({

    "pending": frozenset({
        "shortlisted",
        "accepted",
        "rejected",
    }),

    "shortlisted": frozenset({
        "accepted",
        "rejected",
    }),

    "accepted": frozenset(),

    "rejected": frozenset(),

    "withdrawn": frozenset(),
})


WITHDRAWABLE_STATUSES = frozenset({
    "pending",
    "shortlisted",
})


TERMINAL_APPLICATION_STATUSES = frozenset({
    "accepted",
    "rejected",
    "withdrawn",
})


class ApplicationLifecycle:

    @staticmethod
    def validate_review(
        current_status: str,
        target_status: str,
    ) -> None:

        allowed = EMPLOYER_TRANSITIONS.get(
            current_status,
            frozenset(),
        )

        if target_status not in allowed:

            raise ApplicationInvalidTransitionError(
                f"Cannot transition application from "
                f"{current_status} to {target_status}"
            )

    @staticmethod
    def validate_withdrawal(
        current_status: str,
    ) -> None:

        if current_status not in WITHDRAWABLE_STATUSES:

            raise ApplicationInvalidTransitionError(
                f"Application with status "
                f"{current_status} cannot be withdrawn"
            )

    @staticmethod
    def is_terminal(
        current_status: str,
    ) -> bool:

        return (
            current_status
            in TERMINAL_APPLICATION_STATUSES
        )
