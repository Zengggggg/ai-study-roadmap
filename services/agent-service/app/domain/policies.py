MUTATING_ROUTES = {"ticket", "booking"}


def requires_approval(route: str) -> bool:
    return route in MUTATING_ROUTES
