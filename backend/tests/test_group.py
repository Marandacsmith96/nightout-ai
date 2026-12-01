"""Group preference feature — schema, deterministic merge, planner folding, AI payload.

The live AI call is never exercised (no network in CI); AI services are tested
with a stubbed client that captures the request payload.
"""
import json
import pytest
from pydantic import ValidationError
from types import SimpleNamespace

from app.schemas import MemberPreference, PlanRequest
from app.services import group, planner, ai

HOST = {
    "city": "Denver",
    "date": "2026-12-05",
    "group_size": 6,
    "budget": 60,
    "start_time": "18:00",
    "end_time": "23:30",
    "activities": ["Dinner", "Games & arcade bars"],
    "atmosphere": "Casual & relaxed",
    "transport": "Walking",
    "distance": "Moderate travel between stops is okay",
    "notes": "",
}


# --- T1: MemberPreference schema + PlanRequest.group ---

def test_member_preference_minimal_valid():
    m = MemberPreference(name="Sam", restrictions=["Vegetarian"])
    assert m.budget is None
    assert m.restrictions == ["Vegetarian"]


def test_member_preference_empty_name_rejected():
    with pytest.raises(ValidationError):
        MemberPreference(name="", restrictions=[])


def test_member_preference_budget_out_of_range_rejected():
    with pytest.raises(ValidationError):
        MemberPreference(name="Katie", budget=4)
    with pytest.raises(ValidationError):
        MemberPreference(name="Katie", budget=1001)


def test_plan_request_group_defaults_empty():
    req = PlanRequest(**HOST)
    assert req.group == []


def test_plan_request_accepts_members():
    req = PlanRequest(**{
        **HOST,
        "group": [
            {"name": "Sam", "restrictions": ["Vegetarian"], "budget": 45},
            {"name": "Katie", "restrictions": [], "budget": None},
        ],
    })
    assert len(req.group) == 2
    assert req.group[0].name == "Sam"
    assert req.group[0].budget == 45
    assert req.group[1].budget is None


def test_plan_request_rejects_invalid_member():
    with pytest.raises(ValidationError):
        PlanRequest(**{**HOST, "group": [{"name": "", "budget": 500}]})


# --- T2c: must-do activity — majority / plurality compromise / scattered ---

def test_member_must_do_optional_and_normalized():
    assert MemberPreference(name="Sam", must_do="Dancing").must_do == "dancing"
    assert MemberPreference(name="Sam").must_do == ""
    assert MemberPreference(name="Sam", must_do="  Bowling ").must_do == "bowling"
    with pytest.raises(ValidationError):
        MemberPreference(name="Sam", must_do="skydiving")


def test_merge_majority_must_do_wins():
    req = PlanRequest(**{**HOST, "group": [
        {"name": "A", "must_do": "Dancing"},
        {"name": "B", "must_do": "Dancing"},
        {"name": "C", "must_do": "Dancing"},
        {"name": "D", "must_do": "Bowling"},
        {"name": "E", "must_do": "Bowling"},
    ]})
    merged = group.merge_group(req)
    assert "dancing" in merged.activities
    assert "bowling" not in merged.activities


def test_merge_plurality_compromise_when_no_majority():
    req = PlanRequest(**{**HOST, "group": [
        {"name": "A", "must_do": "Dancing"},
        {"name": "B", "must_do": "Dancing"},
        {"name": "C", "must_do": "Bowling"},
        {"name": "D", "must_do": "Escape rooms"},
    ]})
    merged = group.merge_group(req)
    assert "dancing" in merged.activities


def test_merge_scattered_must_dos_add_nothing():
    req = PlanRequest(**{**HOST, "group": [
        {"name": "A", "must_do": "Dancing"},
        {"name": "B", "must_do": "Bowling"},
        {"name": "C", "must_do": "Escape rooms"},
        {"name": "D", "must_do": "Comedy shows"},
        {"name": "E", "must_do": "Live music"},
    ]})
    merged = group.merge_group(req)
    assert merged.activities == HOST["activities"]


def test_resolve_must_dos_majority_and_scattered_notes():
    majority = [MemberPreference(name=n, must_do=m) for n, m in
                [("A", "Dancing"), ("B", "Dancing"), ("C", "Dancing"), ("D", "Bowling"), ("E", "Bowling")]]
    added, notes = group.resolve_must_dos(majority)
    assert added == ["dancing"]
    assert any("Majority" in n and "dancing" in n for n in notes)

    scattered = [MemberPreference(name=n, must_do=m) for n, m in
                 [("A", "Dancing"), ("B", "Bowling"), ("C", "Escape rooms"), ("D", "Comedy shows"), ("E", "Live music")]]
    added, notes = group.resolve_must_dos(scattered)
    assert added == []
    assert any("scattered" in n.lower() for n in notes)


# --- T2: deterministic merge ---

def test_merge_identity_without_members():
    req = PlanRequest(**HOST)
    merged = group.merge_group(req)
    assert merged.model_dump() == req.model_dump()


def test_merge_unions_restrictions_deduplicated():
    req = PlanRequest(**{
        **HOST,
        "restrictions": ["Gluten-free"],
        "group": [
            {"name": "Sam", "restrictions": ["Vegetarian"]},
            {"name": "Katie", "restrictions": ["Vegetarian", "Dairy-free"]},
        ],
    })
    merged = group.merge_group(req)
    assert sorted(merged.restrictions) == sorted(["Gluten-free", "Vegetarian", "Dairy-free"])


def test_merge_budget_is_lowest_of_all_set_budgets():
    req = PlanRequest(**{
        **HOST,
        "budget": 60,
        "group": [
            {"name": "Sam", "budget": 45},
            {"name": "Katie", "budget": None},  # no opinion -> ignored
            {"name": "Maranda", "budget": 80},  # above host -> can't raise it
        ],
    })
    assert group.merge_group(req).budget == 45


def test_merge_keeps_host_fields():
    req = PlanRequest(**{**HOST, "group": [{"name": "Tom", "budget": 30}]})
    m = group.merge_group(req)
    assert m.city == "Denver"
    assert m.date == "2026-12-05"
    assert m.group_size == 6
    assert m.start_time == "18:00"
    assert m.end_time == "23:30"
    assert m.transport == "Walking"
    assert m.atmosphere == "Casual & relaxed"
    assert m.activities == HOST["activities"]


# --- T3: planner folds the merged group in ---

@pytest.mark.asyncio
async def test_generate_with_group_keeps_original_request_and_notes_compromise():
    req = PlanRequest(**{
        **HOST,
        "budget": 40,
        "group": [{"name": "Sam", "restrictions": ["Vegetarian"], "budget": 25, "must_do": "Bowling"}],
    })
    itin = await planner.generate(req)
    # returned request is the ORIGINAL (form round-trip), not the merged one
    assert itin.request.group == req.group
    assert itin.request.budget == 40
    # the compromise math is surfaced honestly in the notes
    notes = " ".join(itin.edits or [])
    assert "Compromise plan" in notes
    assert "lowest of the group" in notes
    assert "$25/person" in notes
    assert "bowling" in notes  # majority must-do (1 of 1) added and explained
    assert len(itin.stops) >= 1


@pytest.mark.asyncio
async def test_generate_without_group_has_no_compromise_note():
    req = PlanRequest(**HOST)
    itin = await planner.generate(req)
    assert not any("compromise" in n.lower() for n in (itin.edits or []))


# --- T4: AI payload + prompt guidance ---

class _FakeCompletions:
    def __init__(self):
        self.last_kwargs = None

    async def create(self, **kwargs):
        self.last_kwargs = kwargs
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='{"stops": []}'))])


class _FakeClient:
    def __init__(self):
        self.chat = SimpleNamespace(completions=_FakeCompletions())


@pytest.fixture
def fake_ai_client(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    client = _FakeClient()
    monkeypatch.setattr(ai, "_client", lambda: client)
    return client


@pytest.mark.asyncio
async def test_ai_payload_includes_group_members(fake_ai_client):
    request = {
        **HOST,
        "group": [
            {"name": "Sam", "restrictions": ["Vegetarian"], "budget": 45, "must_do": "Dancing"},
            {"name": "Katie", "restrictions": [], "budget": None, "must_do": ""},
        ],
    }
    await ai.propose_itinerary(request, [])
    messages = fake_ai_client.chat.completions.last_kwargs["messages"]
    payload = json.loads(messages[-1]["content"])
    members = payload["group_members"]
    assert members[0]["name"] == "Sam"
    assert members[0]["restrictions"] == ["Vegetarian"]
    assert members[0]["budget_per_person"] == 45
    assert members[0]["must_do"] == "Dancing"
    assert members[1]["budget_per_person"] is None
    assert members[1]["must_do"] == ""


@pytest.mark.asyncio
async def test_ai_payload_omits_group_when_empty(fake_ai_client):
    await ai.propose_itinerary({**HOST, "group": []}, [])
    messages = fake_ai_client.chat.completions.last_kwargs["messages"]
    payload = json.loads(messages[-1]["content"])
    assert "group_members" not in payload


def test_ai_system_prompt_has_compromise_rule():
    assert "fit the most members" in ai._SYSTEM
