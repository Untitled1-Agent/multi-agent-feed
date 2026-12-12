"""Pure functions for bounded typed scoring. No model or transport dependency."""

import math


def payload(body, roles, model="verdict-1.4"):
    """Build the System One request in candidate order."""
    return {"state": body, "model": model, "questions": {
        f"q{i}": {"type": "noul", "instructions":
                  f"Does this message affect someone whose responsibility is to {role}?"}
        for i, role in enumerate(roles)
    }}


def unpack_scores(output, count):
    """Reject missing, extra or malformed decisions as one failed batch."""
    if not isinstance(output, dict) or not isinstance(output.get("answers"), dict):
        raise ValueError("Missing System One answers")
    answers = output["answers"]
    if answers.keys() != {f"q{i}" for i in range(count)}:
        raise ValueError("Unexpected System One question IDs")
    scores = []
    for i in range(count):
        answer = answers[f"q{i}"]
        if not isinstance(answer, dict) or answer.get("type") != "noul":
            raise ValueError("Expected a noul decision")
        value = answer.get("noul")
        if type(value) not in (int, float) or not 0 <= value <= 1 or not math.isfinite(value):
            raise ValueError("Invalid System One score")
        scores.append(value)
    return scores


def blend(lexical, typed, *, threshold, cap):
    """Return accepted (agent, score) pairs for up to three non-direct candidates."""
    if len(lexical) > 3 or lexical.keys() != typed.keys():
        raise ValueError("Expected matching, bounded candidates")
    if not 0 < threshold <= 1 or type(cap) is not int or not 1 <= cap <= 3:
        raise ValueError("Invalid blend configuration")
    scores = [(a, (round(v, 8) + typed[a]) / 2) for a, v in lexical.items()]
    return [(a, v) for a, v in sorted(scores, key=lambda x: (-x[1], x[0]))[:cap] if v >= threshold]
