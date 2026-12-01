/* Payload adapter: the form works in camelCase (JS-friendly), the API
   contract (backend/app/schemas.py) is snake_case. This is the ONE place
   the conversion happens — form submit, Surprise Me, and edit requests all
   go through it so the two sides can never drift again. */

export function toApiPlan(p) {
  if (!p) return null;
  return {
    city: p.city,
    state: p.state,
    date: p.date,
    group_size: p.groupSize,
    budget: p.budget,
    start_time: p.startTime,
    end_time: p.endTime,
    restrictions: p.restrictions ?? [],
    activities: p.activities ?? [],
    atmosphere: p.atmosphere,
    transport: p.transport,
    distance: p.distance,
    notes: p.notes ?? "",
    group: (p.members ?? []).map((m) => ({
      name: m.name,
      restrictions: m.restrictions ?? [],
      budget: m.budget ? Number(m.budget) : null,
      must_do: m.mustDo ?? "",
    })),
  };
}

export function fromApiPlan(p) {
  if (!p) return null;
  const { group_size, start_time, end_time, group, ...rest } = p;
  return {
    ...rest,
    groupSize: group_size,
    startTime: start_time,
    endTime: end_time,
    members: (group ?? []).map((g) => ({
      name: g.name,
      restrictions: g.restrictions ?? [],
      otherRestriction: "",
      budget: g.budget ?? "",
      mustDo: g.must_do ?? "",
    })),
  };
}
