"""Adaptive constraint-satisfaction ILP paper generator (90 Qs, 9/topic, <= 6/setter, comparable difficulty)."""

from collections import Counter

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

from app.config import get_settings
from app.models import Question

settings = get_settings()

DEFAULT_DIFFICULTY_PROFILE: dict[str, int] = {"EASY": 27, "MEDIUM": 45, "HARD": 18}


class PaperGenerationError(Exception):
    """Raised when the question bank cannot satisfy all paper constraints."""


def select_questions_ilp(
    questions: list[Question],
    topic_ids: list[int],
    exclude_question_ids: set[str] | None = None,
    target_difficulty_profile: dict[str, int] | None = None,
) -> list[Question]:
    """Select 90 questions satisfying 9/topic, <= 6/setter, non-overlap cooldown, and comparable difficulty."""
    pool = [q for q in questions if not exclude_question_ids or q.id not in exclude_question_ids]
    if len(pool) < settings.QUESTIONS_PER_PAPER:
        # Fall back to full pool only if cooldown left fewer than 90 questions
        pool = list(questions)

    n = len(pool)
    if n < settings.QUESTIONS_PER_PAPER:
        raise PaperGenerationError(
            f"Need at least {settings.QUESTIONS_PER_PAPER} approved questions, found {n}"
        )
    if len(topic_ids) != settings.NUM_TOPICS:
        raise PaperGenerationError(
            f"Expected {settings.NUM_TOPICS} topics, found {len(topic_ids)}"
        )

    profile = target_difficulty_profile or DEFAULT_DIFFICULTY_PROFILE
    diff_avail = Counter(q.difficulty for q in pool)
    use_diff_bounds = (
        sum(profile.values()) == settings.QUESTIONS_PER_PAPER
        and all(diff_avail[d] >= cnt for d, cnt in profile.items())
    )

    # Try with comparable difficulty constraints first; if infeasible due to topic/setter skew, relax difficulty only
    for enforce_diff in ([True, False] if use_diff_bounds else [False]):
        rng = np.random.default_rng()
        objective = rng.uniform(0.1, 1.0, size=n)

        rows: list[np.ndarray] = []
        lb: list[float] = []
        ub: list[float] = []

        # 1. Total questions == 90
        rows.append(np.ones(n, dtype=float))
        lb.append(float(settings.QUESTIONS_PER_PAPER))
        ub.append(float(settings.QUESTIONS_PER_PAPER))

        # 2. Exact 9 questions per topic across all 10 topics
        for tid in topic_ids:
            row = np.array([1.0 if q.topic_id == tid else 0.0 for q in pool], dtype=float)
            if row.sum() < settings.QUESTIONS_PER_TOPIC:
                raise PaperGenerationError(
                    f"Topic {tid} has only {int(row.sum())} approved questions; needs {settings.QUESTIONS_PER_TOPIC}"
                )
            rows.append(row)
            lb.append(float(settings.QUESTIONS_PER_TOPIC))
            ub.append(float(settings.QUESTIONS_PER_TOPIC))

        # 3. Maximum 6 questions per setter
        setter_ids = sorted({q.setter_id for q in pool})
        for sid in setter_ids:
            row = np.array([1.0 if q.setter_id == sid else 0.0 for q in pool], dtype=float)
            rows.append(row)
            lb.append(0.0)
            ub.append(float(settings.MAX_QUESTIONS_PER_SETTER_PER_PAPER))

        # 4. Comparable difficulty band (+/- 3 tolerance around target profile)
        if enforce_diff:
            for diff_label, target_cnt in profile.items():
                row = np.array([1.0 if q.difficulty == diff_label else 0.0 for q in pool], dtype=float)
                rows.append(row)
                lb.append(float(max(0, target_cnt - 3)))
                ub.append(float(min(settings.QUESTIONS_PER_PAPER, target_cnt + 3)))

        A = np.vstack(rows)
        result = milp(
            c=objective,
            integrality=np.ones(n, dtype=int),
            bounds=Bounds(np.zeros(n), np.ones(n)),
            constraints=LinearConstraint(A, lb, ub),
        )
        if result.success:
            selected = [pool[i] for i, val in enumerate(result.x) if val > 0.5]
            validate_paper_constraints(selected, topic_ids)
            return selected

    raise PaperGenerationError("ILP solver failed to find a feasible 90-question paper")


def compute_paper_difficulty_metrics(
    selected: list[Question],
    target_profile: dict[str, int] | None = None,
) -> tuple[dict[str, int], float]:
    """Return difficulty breakdown and comparability index (1.0 = exact match to target profile)."""
    profile = target_profile or DEFAULT_DIFFICULTY_PROFILE
    counts = Counter(q.difficulty for q in selected)
    breakdown = {
        "EASY": counts.get("EASY", 0),
        "MEDIUM": counts.get("MEDIUM", 0),
        "HARD": counts.get("HARD", 0),
    }
    total = max(len(selected), 1)
    l1_diff = sum(abs(breakdown[k] - profile.get(k, 0)) for k in ("EASY", "MEDIUM", "HARD"))
    comparability = round(max(0.0, 1.0 - (l1_diff / (2.0 * total))), 4)
    return breakdown, comparability


def validate_paper_constraints(selected: list[Question], topic_ids: list[int]) -> None:
    """Assert hard domain invariants on the selected 90-question set."""
    if len(selected) != settings.QUESTIONS_PER_PAPER:
        raise PaperGenerationError(f"Selected {len(selected)} questions instead of {settings.QUESTIONS_PER_PAPER}")

    topic_counts = Counter(q.topic_id for q in selected)
    for tid in topic_ids:
        if topic_counts[tid] != settings.QUESTIONS_PER_TOPIC:
            raise PaperGenerationError(f"Topic {tid} count {topic_counts[tid]} != {settings.QUESTIONS_PER_TOPIC}")

    setter_counts = Counter(q.setter_id for q in selected)
    max_per_setter = max(setter_counts.values(), default=0)
    if max_per_setter > settings.MAX_QUESTIONS_PER_SETTER_PER_PAPER:
        raise PaperGenerationError(
            f"Setter cap violated: {max_per_setter} > {settings.MAX_QUESTIONS_PER_SETTER_PER_PAPER}"
        )
