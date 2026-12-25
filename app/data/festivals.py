from datetime import date, timedelta
from typing import List, Dict, Any, Optional, Tuple

# Update dates each year (YYYY, M, D)
FESTIVALS: List[Dict[str, Any]] = [
    {
        "name": "Holi",
        "start_date": date(2027, 3, 20),
        "end_date": date(2027, 3, 22),
        "pre_days": 5,
        "taper_days": 2,
        "multiplier": 2.0,
        "keywords": ["gulal", "color", "gujiya", "maida", "oil", "tel", "cold drink", "namkeen", "thandai"],
    },
    {
        "name": "Navratri",
        "start_date": date(2027, 10, 1),
        "end_date": date(2027, 10, 9),
        "pre_days": 4,
        "taper_days": 2,
        "multiplier": 2.5,
        "keywords": ["sabudana", "kuttu", "sendha", "milk", "doodh", "singhara", "dry fruit", "makhana"],
    },
    {
        "name": "Diwali",
        "start_date": date(2027, 10, 27),
        "end_date": date(2027, 10, 29),
        "pre_days": 7,
        "taper_days": 2,
        "multiplier": 2.5,
        "keywords": ["ghee", "oil", "tel", "sugar", "cheeni", "dry fruit", "sweet", "mithai", "diya", "gift"],
    },
    {
        "name": "Eid",
        "start_date": date(2027, 3, 10),
        "end_date": date(2027, 3, 11),
        "pre_days": 5,
        "taper_days": 1,
        "multiplier": 2.0,
        "keywords": ["sevai", "vermicelli", "sugar", "cheeni", "dry fruit", "milk", "doodh", "khoya"],
    },
]


def get_festival_status(today: Optional[date] = None) -> Dict[str, Any]:
    """
    Returns the current festival phase:
    - 'pre': within pre_days before start_date (boost demand)
    - 'active': between start_date and end_date (boost demand, check taper)
    - 'post_cleanup': 1 to 3 days after end_date (trigger leftover cleanup alerts)
    - 'none': normal day
    """
    today = today or date.today()

    for fest in FESTIVALS:
        pre_start = fest["start_date"] - timedelta(days=fest["pre_days"])
        taper_start = fest["end_date"] - timedelta(days=fest["taper_days"] - 1)
        cleanup_end = fest["end_date"] + timedelta(days=3)

        if pre_start <= today < fest["start_date"]:
            days_left = (fest["start_date"] - today).days
            return {"phase": "pre", "festival": fest, "days_to_start": days_left, "in_taper": False}

        if fest["start_date"] <= today <= fest["end_date"]:
            in_taper = today >= taper_start
            return {"phase": "active", "festival": fest, "days_to_start": 0, "in_taper": in_taper}

        if fest["end_date"] < today <= cleanup_end:
            return {"phase": "post_cleanup", "festival": fest, "days_to_start": 0, "in_taper": False}

    return {"phase": "none", "festival": None, "days_to_start": 0, "in_taper": False}


def is_festival_date(d: date) -> bool:
    """Used to mask out inflated festival days from the 14-day normal velocity baseline."""
    for fest in FESTIVALS:
        window_start = fest["start_date"] - timedelta(days=fest["pre_days"])
        if window_start <= d <= fest["end_date"]:
            return True
    return False


def matches_festival_item(item_name: str, fest: Dict[str, Any]) -> bool:
    name_lower = item_name.lower()
    return any(kw in name_lower for kw in fest["keywords"])