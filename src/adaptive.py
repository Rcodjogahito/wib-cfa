"""
WIB CFA — Adaptive question selection.

Weighting logic:
  - Topic mastery 0-30%  → 5x  (critical weakness)
  - Topic mastery 30-50% → 3x  (weakness)
  - Topic mastery 50-70% → 2x  (needs work)
  - Topic mastery 70%+   → 1x  (strong)
  - Previously wrong question (any topic) → additional 2x multiplier
  - Unseen topic (no attempts yet) → treated as 0% mastery → 5x
"""

import random
from typing import Optional, List, Dict
from src.database import Database


def _topic_weight(mastery: float) -> int:
    if mastery < 30:
        return 5
    if mastery < 50:
        return 3
    if mastery < 70:
        return 2
    return 1


def get_weighted_questions(
    user_id: str,
    topic: Optional[str] = None,
    n: int = 20,
    db: Optional[Database] = None,
    source_group: Optional[str] = None,
) -> List[Dict]:
    """
    Return `n` questions weighted by user profile.
    Combines topic-level mastery gradient with per-question wrong-answer boost.
    """
    if db is None:
        from src.database import get_db
        db = get_db()

    progress = db.get_progress(user_id)
    mastery_map: Dict[str, float] = {
        r["topic"]: float(r.get("mastery_pct") or 0) for r in progress
    }

    # Questions the user has answered incorrectly get an extra 2x boost
    wrong_ids: set = set(db.get_wrong_question_ids(user_id, limit=400))

    if topic and topic != "All":
        pool_size = max(n * 5, 100)
        pool = db.get_questions(topic=topic, n=pool_size, source_group=source_group)
    else:
        pool_size = min(n * 10, 700)
        pool = db.get_questions(n=pool_size, source_group=source_group)

    if not pool:
        return []

    weighted: List[Dict] = []
    for q in pool:
        mastery = mastery_map.get(q.get("topic", ""), 0.0)
        tw = _topic_weight(mastery)
        wrong_boost = 2 if q.get("id") in wrong_ids else 1
        total_weight = tw * wrong_boost
        for _ in range(total_weight):
            weighted.append(q)

    random.shuffle(weighted)

    seen: set = set()
    unique: List[Dict] = []
    for q in weighted:
        qid = q.get("id")
        if qid not in seen:
            seen.add(qid)
            unique.append(q)
        if len(unique) >= n:
            break

    # Pad if pool was too small (shouldn't happen with 7k+ questions)
    if len(unique) < n:
        for q in pool:
            if q.get("id") not in seen:
                unique.append(q)
                seen.add(q.get("id"))
            if len(unique) >= n:
                break

    return unique[:n]


def _spread_by_module(wrong: List[Dict], others: List[Dict], n: int) -> List[Dict]:
    """Pick n questions, round-robin over learning modules (module_no) so a topic
    is covered across its modules; inside each module, previously wrong
    questions come first. Questions without a module form one group."""
    groups: Dict = {}
    for q in wrong + others:          # wrong first keeps their priority in each group
        groups.setdefault(q.get("module_no"), []).append(q)
    order = list(groups)
    random.shuffle(order)
    picked: List[Dict] = []
    while len(picked) < n and any(groups[k] for k in order):
        for k in order:
            if groups[k] and len(picked) < n:
                picked.append(groups[k].pop(0))
    return picked


def get_exam_questions(
    user_id: str,
    topic_counts: Dict[str, int],
    db: Optional[Database] = None,
    source_group: Optional[str] = None,
) -> List[Dict]:
    """
    Fetch questions for exam simulator respecting CFA topic counts.
    Within each topic the questions are spread across its learning modules,
    and inside a module the user's previously wrong questions come first.
    source_group: None = all sources, "official" / "wib" (see Database.get_questions).
    """
    if db is None:
        from src.database import get_db
        db = get_db()

    wrong_ids: set = set(db.get_wrong_question_ids(user_id, limit=500))

    all_qs: List[Dict] = []
    for topic, n in topic_counts.items():
        pool = db.get_questions(topic=topic, n=max(n * 6, 60), source_group=source_group)
        random.shuffle(pool)
        wrong_in_topic = [q for q in pool if q["id"] in wrong_ids]
        others = [q for q in pool if q["id"] not in wrong_ids]
        all_qs.extend(_spread_by_module(wrong_in_topic, others, n))

    random.shuffle(all_qs)
    return all_qs
