"""Group preference merging — the deterministic half of the compromise planner.

The host's PlanRequest is the baseline of the night (city, date, window, group
size, transport all stay the host's). Each group member's preferences are
folded in with plain rules, never by the AI:
- restrictions: union, deduped, host's first (all diets respected — they bind
  whenever a stop serves food)
- budget: min of every per-person cap that is set (nobody gets priced out)
- must_do: majority of the group wins outright; a single clear plurality
  (best pick with >= 2 votes, no majority) is added as a compromise; fully
  scattered picks (no leader) add nothing, and the decision is explained in
  the itinerary notes
Everything else is left untouched. `merge_group` is the identity when no
members were submitted, so the single-person flow is byte-for-byte unchanged.
"""
from __future__ import annotations

from collections import Counter

from app.schemas import MemberPreference, PlanRequest


def resolve_must_dos(group: list[MemberPreference]) -> tuple[list[str], list[str]]:
    """Decide which must-do activities make the cut.

    Returns (added_activities, note_lines). Majority of the whole group wins;
    otherwise a unique plurality leader with at least 2 votes is a compromise;
    otherwise the preferences are too scattered to force on the group.
    """
    must_dos = [m.must_do for m in group if m.must_do]
    if not must_dos:
        return [], []

    counts = Counter(must_dos)
    majority_threshold = len(group) // 2 + 1
    winners = [a for a, c in counts.items() if c >= majority_threshold]

    if winners:  # at most one activity can clear a strict majority
        votes = counts[winners[0]]
        return winners[:1], [
            f"Majority must-do added: {winners[0]} ({votes} of {len(group)})."
        ]

    top = max(counts.values())
    leaders = [a for a, c in counts.items() if c == top]
    if top >= 2 and len(leaders) == 1:
        return leaders[:1], [
            f"No majority — compromise on the most-requested pick: {leaders[0]} ({top} of {len(group)})."
        ]

    return [], [
        "Must-do preferences were too scattered to call — planning around the host's picks."
    ]


def merge_group(request: PlanRequest) -> PlanRequest:
    """Fold member preferences into a working request (identity when none)."""
    if not request.group:
        return request

    member_budgets = [m.budget for m in request.group if m.budget is not None]
    budget = min([request.budget, *member_budgets]) if member_budgets else request.budget

    restrictions = list(dict.fromkeys(
        [*request.restrictions, *(r for m in request.group for r in m.restrictions)]
    ))

    added_must_dos, _ = resolve_must_dos(request.group)
    activities = list(dict.fromkeys([*request.activities, *added_must_dos]))

    return request.model_copy(update={
        "budget": budget,
        "restrictions": restrictions,
        "activities": activities,
    })
