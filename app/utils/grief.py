"""
Canonical Grief Score calculation — used everywhere in the system.

The Grief Score formula from the project spec:
    Days Unresolved (non-linear) × Severity × Zone Sensitivity
    × Population Factor × Seasonal Multiplier × Complaint Harm Weight

This module ensures consistent grief calculations across:
- Filing complaints (complaint_service.py)
- Displaying grief scores (grief router)
- Background jobs updating scores
"""


def calculate_grief_score(
    days_unresolved: int,
    severity: int,
    complaint_type: str,
    zone_sensitivity: float = 1.0,
    affected_population: int = 100,
    seasonal_multiplier: float = 1.0,
) -> float:
    """
    Canonical Grief Score formula.
    Non-linear time component compounds like debt.
    
    Args:
        days_unresolved: Days since complaint was filed
        severity: Complaint severity (1-5)
        complaint_type: Type of complaint for harm weight
        zone_sensitivity: Zone multiplier (hospital=3.0, school=2.5, etc.)
        affected_population: Estimated affected population
        seasonal_multiplier: Seasonal adjustment (monsoon for drainage, etc.)
    
    Returns:
        Grief score as a float
    """
    # Non-linear time component — compounds like debt
    # Day 1: 2.0, Day 30: 31.0, Day 60: ~76.6 (exponential after day 30)
    if days_unresolved <= 30:
        time_weight = float(days_unresolved) + 1.0
    else:
        time_weight = 30.0 + ((days_unresolved - 30) ** 1.5)

    # Harm weight by complaint type
    harm_weights = {
        "Public Safety & Emergency": 5.0,
        "Water & Drainage": 4.0,
        "Electricity & Utilities": 3.5,
        "Public Health & Environment": 3.5,
        "Roads & Infrastructure": 2.5,
        "Solid Waste & Sanitation": 2.0,
        "Civic Services & Administration": 2.0,
        "Encroachment & Planning": 1.5,
        "Other": 1.0,
        # Legacy/test type mappings
        "ROAD": 2.5,
        "WATER": 4.0,
        "ELECTRICITY": 3.5,
        "WASTE": 2.0,
        "DRAINAGE": 4.0,
    }
    harm_weight = harm_weights.get(complaint_type, 1.0)

    # Population impact (normalized — 100 people = 1.0, 1000 people = ~3.16)
    population_factor = max(1.0, (affected_population / 100) ** 0.5)

    score = (
        time_weight
        * severity
        * zone_sensitivity
        * population_factor
        * seasonal_multiplier
        * harm_weight
    )

    return round(score, 2)
