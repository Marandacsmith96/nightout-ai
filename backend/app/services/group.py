"""Group preference merging — the deterministic half of the compromise planner.

The host's PlanRequest is the baseline of the night (city, date, window, group
size, transport all stay the host's). Each group member's preferences are
folded in with plain rules, never by the AI:
- restrictions: union, deduped, host's first (all diets respected — they bind
  whenever a stop serves food)
- budget: min of every per-person cap that is set (nobody gets priced out)
Everything else is left untouched. `merge_group` is the identity when no
members were submitted, so the single-person flow is byte-for-byte unchanged.
"""
from __future__ import annotations

from app.schemas import PlanRequest


def merge_group(request: PlanRequest) -> PlanRequest:
    """Fold member preferences into a working request (identity when none)."""
    if not request.group:
        return request

    member_budgets = [m.budget for m in request.group if m.budget is not None]
    budget = min([request.budget, *member_budgets]) if member_budgets else request.budget

    restrictions = list(dict.fromkeys(
        [*request.restrictions, *(r for m in request.group for r in m.restrictions)]
    ))

    return request.model_copy(update={"budget": budget, "restrictions": restrictions})
