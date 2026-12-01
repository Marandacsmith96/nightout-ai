"""NightOut AI — API contract (Phase 2).

Every object the frontend and the AI planner exchange is defined here so the
whole pipeline validates against one schema and nothing fabricated slips
through unchecked.
"""
from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

# The 13 activity kinds the planner knows (mirrors frontend ACTIVITIES and
# planner.KIND_DURATION_MIN keys; canonical for member must-do validation).
KNOWN_ACTIVITIES: tuple[str, ...] = (
    "dinner",
    "cocktail bars",
    "casual drinks",
    "live music",
    "dancing",
    "comedy shows",
    "concerts",
    "games & arcade bars",
    "bowling",
    "escape rooms",
    "outdoor activities",
    "dessert or coffee",
    "something unexpected",
)


class MemberPreference(BaseModel):
    """One group member's preferences for the compromise planner.

    The host's request stays the baseline of the night; each member may add
    dietary needs, a personal per-person budget, and one must-do activity.
    Folding happens in `group.merge_group` — deterministically, never by the
    AI. Every field is optional (blank = no opinion); name is the only
    required identity field.
    """
    name: str = Field(min_length=1, max_length=40)
    restrictions: list[str] = []
    budget: int | None = Field(default=None, ge=5, le=1000)  # own per-person cap; None = no opinion
    must_do: str = ""  # one preferred activity kind; "" = no opinion

    @field_validator("must_do")
    @classmethod
    def _normalize_must_do(cls, v: str) -> str:
        v = (v or "").strip().lower()
        if v and v not in KNOWN_ACTIVITIES:
            raise ValueError(f"must_do must be one of the known activities: {', '.join(KNOWN_ACTIVITIES)}")
        return v


class PlanRequest(BaseModel):
    """What the user tells us about their night (submitted by the form)."""
    city: str = Field(min_length=1, max_length=80)
    state: str = ""
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")  # YYYY-MM-DD
    group_size: int = Field(ge=1, le=20)
    budget: int = Field(ge=5, le=1000)  # $ per person
    start_time: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")  # HH:MM (24h)
    end_time: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")  # HH:MM (24h); may be <= start_time to mean "ends after midnight"
    restrictions: list[str] = []
    activities: list[str] = []
    atmosphere: str = "Casual & relaxed"
    transport: str = "Walking"
    distance: str = "Moderate travel between stops is okay"
    notes: str = ""
    group: list[MemberPreference] = Field(default_factory=list)  # members' preferences; [] = single-person flow unchanged


class Venue(BaseModel):
    """A normalized place from Google Places (live) or the sample catalog (demo).

    `source` is always explicit so the UI can badge demo data and the planner
    never treats sample entries as verified facts.
    """
    id: str
    name: str
    address: str = ""
    lat: float
    lng: float
    rating: float | None = None
    rating_verified: bool = False
    price_level: int | None = None  # 0 unknown .. 4 $$$$
    price_verified: bool = False
    cost_estimate_per_person: int | None = None  # derived, clearly an estimate
    hours: list[str] | None = None
    hours_verified: bool = False
    tags: list[str] = []
    photo_reference: str | None = None
    photo_url: str | None = None
    google_maps_url: str = ""
    source: str = "demo"  # "google_places" | "demo"
    source_label: str = "Demo sample place"

    @property
    def price_label(self) -> str:
        if self.price_level is None or self.price_level <= 0:
            return "price unknown"
        return "$" * self.price_level


class VenueSearchResponse(BaseModel):
    query: str
    city: str
    source: str
    source_label: str
    note: str = ""
    venues: list[Venue] = []


class TravelEstimate(BaseModel):
    mode: str  # walking | driving | transit
    distance_m: int
    duration_min: int
    source: str  # "google_routes" | "estimated"
    source_label: str


class ItineraryStop(BaseModel):
    """One stop in a generated night (Phase 3 fills these; schema defined now)."""
    index: int
    kind: str  # dinner | activity | drinks | dessert | coffee | walk ...
    title: str
    start: str
    end: str
    venue: Venue | None = None
    note: str = ""  # why it fits the group
    travel_from_previous_min: int | None = None
    travel_from_previous_mode: str | None = None
    travel_from_previous_source: str | None = None
    cost_per_person: int | None = None
    cost_verified: bool = False


class BudgetSummary(BaseModel):
    per_person_total: int
    budget: int
    remaining: int
    lines: list[dict] = Field(default_factory=list)  # [{label, amount, verified}]
    note: str = "Estimates may exclude taxes, tips, and fees."


class Itinerary(BaseModel):
    id: str
    city: str
    date: str
    stops: list[ItineraryStop]
    budget: BudgetSummary
    generated_at: str = ""
    demo: bool = False
    demo_note: str = ""
    edits: list[str] = []
    request: PlanRequest | None = None  # preferences that produced this version


class EditRequest(BaseModel):
    """A conversational change to an existing itinerary."""
    instruction: str = Field(min_length=1, max_length=500)
    request: PlanRequest  # current plan request (may have been edited before)
    itinerary: Itinerary  # the itinerary as currently displayed
    locked_indices: list[int] = []


class EditResponse(BaseModel):
    itinerary: Itinerary
    reply: str


class RegenerateRequest(BaseModel):
    request: PlanRequest
    locked_indices: list[int] = []


# --- Phase 7: multimodal media responses ---


class PosterResponse(BaseModel):
    """AI-generated promo poster for an itinerary.

    `available: false` is a normal, honest answer (feature not configured),
    not an error — the UI turns it into a friendly note.
    """
    available: bool
    media_type: str = ""  # e.g. image/png
    data_b64: str = ""  # base64 payload when available
    source: str = "not configured"  # "flux" | "not configured"
    source_label: str = ""
    prompt: str = ""  # the exact prompt sent (reproducible + honest)
    note: str = ""


class VoiceoverResponse(BaseModel):
    """AI-generated spoken summary of an itinerary (Chatterbox TTS)."""
    available: bool
    media_type: str = ""  # e.g. audio/mpeg
    data_b64: str = ""
    source: str = "not configured"  # "chatterbox" | "not configured"
    source_label: str = ""
    narration: str = ""  # the exact spoken text (reproducible + honest)
    note: str = ""
