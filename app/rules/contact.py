"""May we contact this member? First matching rule wins."""
ALLOWED, BLOCKED, UNKNOWN = "allowed", "blocked", "unknown"
OPT_OUT_VALUES = {"y", "yes", "1"}
OPT_IN_VALUES = {"n", "no", "0"}


def opt_out_state(raw) -> str:
    value = str(raw if raw is not None else "").strip().lower()
    if value in OPT_OUT_VALUES:
        return BLOCKED
    if value in OPT_IN_VALUES:
        return ALLOWED
    return UNKNOWN


def consent(deceased: bool, asked_not_to_call: bool, opt_out: str) -> tuple[str, str | None]:
    if deceased:
        return BLOCKED, "deceased"
    if asked_not_to_call or opt_out == BLOCKED:
        return BLOCKED, "opted_out"
    if opt_out == UNKNOWN:
        return UNKNOWN, "consent_not_recorded"
    return ALLOWED, None
