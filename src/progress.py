"""
WIB CFA — Progress and mastery calculations (universe-aware).
"""

from typing import Dict, List, Optional

from src.universe import config, topics


def compute_mastery_map(progress_rows: List[Dict],
                        universe: Optional[str] = None) -> Dict[str, float]:
    """Return {topic: mastery_pct} for the 10 topics of the universe (0.0 if not started)."""
    result = {t: 0.0 for t in topics(universe)}
    for row in progress_rows:
        topic = row.get("topic")
        if topic in result:
            result[topic] = float(row.get("mastery_pct") or 0.0)
    return result


def count_mastered(mastery_map: Dict[str, float], threshold: float = 70.0) -> int:
    return sum(1 for v in mastery_map.values() if v >= threshold)


def weak_topics(mastery_map: Dict[str, float], threshold: float = 50.0) -> List[str]:
    return [t for t, v in mastery_map.items() if v < threshold]


def readiness_score(mastery_map: Dict[str, float], universe: Optional[str] = None) -> float:
    """Weighted readiness estimate based on the universe's CFA exam topic weights."""
    weights = config(universe)["weights"]
    score = sum(mastery_map.get(t, 0.0) * w for t, w in weights.items())
    return round(score, 1)
