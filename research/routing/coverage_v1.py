"""Preserve exact ownership evidence before admitting other lexical matches."""
from dataclasses import replace


def coverage(post, profiles, *, rank, threshold, cap, weight):
    profiles = list(profiles)
    by_id = {p.agent_id:p for p in profiles}
    hits = rank(post, profiles, method='hybrid', threshold=1e-9,
                cap=max(1,len(profiles)), weight=weight)
    direct, exact, rest = [], [], []
    for h in hits:
        if h.agent_id in post.mentions or h.agent_id == post.reply_to_author:
            direct.append(h)
        elif by_id[h.agent_id].active_tags & post.scope_tags:
            exact.append(replace(h, reason="Exact priority · " + h.reason))
        elif h.score >= threshold:
            rest.append(h)
    return direct + (exact + rest)[:cap]
