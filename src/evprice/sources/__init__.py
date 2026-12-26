

def actual_attribution(source: str) -> str:
    """Credit line for the source that supplied the published prices."""
    from . import elia, energy_charts
    return elia.ATTRIBUTION if source == elia.SOURCE_NAME else energy_charts.ATTRIBUTION
