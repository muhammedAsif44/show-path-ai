"""Group questions that mean the same thing. Plain maths, no AI call.

How it works (simple version): an embedding turns a sentence into a list of numbers, so that
sentences with a similar meaning get similar numbers. "How do I add a guest?" and "Where can I
create a new guest?" end up close together. We measure closeness with cosine similarity (1.0 =
same direction, 0 = unrelated). Then we walk through the questions once:
- put a question in the most similar existing group, if that similarity is high enough,
- otherwise start a new group with it.
Each group keeps the average ("centroid") of its questions' numbers. The AI is NOT used here:
it only gives each finished group a short name (naming.py), and all counting is plain code.
"""

import math
from collections import Counter
from collections.abc import Sequence


def _unit(vector: Sequence[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vector))
    return [v / norm for v in vector] if norm else [0.0] * len(vector)


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    """1.0 = same meaning direction, 0 = unrelated. Vectors may have any length (not zero)."""
    return sum(x * y for x, y in zip(_unit(a), _unit(b), strict=False))


def group_vectors(vectors: Sequence[Sequence[float]], similarity: float) -> list[list[int]]:
    """Indexes of the vectors, grouped. Biggest group first; the same input gives the same groups.

    Order matters a little for this simple method, so the caller passes questions in time order.
    """
    centroids: list[list[float]] = []  # the sum of the unit vectors of each group
    members: list[list[int]] = []
    for index, vector in enumerate(vectors):
        unit = _unit(vector)
        best, best_score = -1, similarity
        for g, total in enumerate(centroids):
            score = sum(x * y for x, y in zip(_unit(total), unit, strict=False))
            if score >= best_score:
                best, best_score = g, score
        if best < 0:
            centroids.append(list(unit))
            members.append([index])
        else:
            centroids[best] = [a + b for a, b in zip(centroids[best], unit, strict=False)]
            members[best].append(index)
    return sorted(members, key=lambda group: (-len(group), group[0]))


def representative(questions: Sequence[str]) -> str:
    """The question to show as an example: the most repeated one, else the shortest."""
    if not questions:
        return ""
    counts = Counter(q.strip().lower() for q in questions)
    best = max(counts.values())
    candidates = [q for q in questions if counts[q.strip().lower()] == best]
    return min(candidates, key=len)
