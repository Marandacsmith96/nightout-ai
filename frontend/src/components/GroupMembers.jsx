/* Group preferences — the host adds each friend's own tastes on the same screen
   (diet, personal budget, and one must-do activity). Every field is optional;
   a member with no opinion simply leaves fields blank. The backend folds these
   in deterministically (see backend/app/services/group.py). */
import { Chip, Field } from "./kit.jsx";
import { ACTIVITIES, FOOD_RESTRICTIONS } from "../lib/nightOptions.js";

export const EMPTY_MEMBER = { name: "", restrictions: [], otherRestriction: "", budget: "", mustDo: "" };

export default function GroupMembers({ members = [], onChange }) {
  const update = (i, patch) => onChange(members.map((m, idx) => (idx === i ? { ...m, ...patch } : m)));
  const remove = (i) => onChange(members.filter((_, idx) => idx !== i));
  const add = () => onChange([...members, { ...EMPTY_MEMBER }]);

  const toggleRestriction = (i, r) => {
    const m = members[i];
    const active = m.restrictions.includes(r);
    update(i, { restrictions: active ? m.restrictions.filter((x) => x !== r) : [...m.restrictions, r] });
  };

  return (
    <div className="group-members">
      <div className="group-members-head">
        <strong>👥 Who else is coming?</strong>
        <span className="group-members-hint">
          Optional — add each friend&apos;s own diet, personal budget, and must-do activity. Any field can stay blank.
        </span>
      </div>

      {members.map((m, i) => (
        <div className="member-row" key={i}>
          <div className="member-row-top">
            <Field label={`Friend ${i + 1}`}>
              <input
                className="input"
                placeholder="Name"
                value={m.name}
                onChange={(e) => update(i, { name: e.target.value })}
              />
            </Field>
            <button
              type="button"
              className="member-remove"
              title="Remove this friend"
              aria-label={`Remove ${m.name || `friend ${i + 1}`}`}
              onClick={() => remove(i)}
            >
              ✕
            </button>
          </div>

          <Field label="Dietary needs" hint="counts once there is food on the plan" full>
            <div className="chips">
              {FOOD_RESTRICTIONS.map((r) => (
                <Chip key={r} label={r} active={m.restrictions.includes(r)} onClick={() => toggleRestriction(i, r)} />
              ))}
            </div>
            {m.restrictions.includes("Other (type below)") ? (
              <Field label="Other restriction">
                <input
                  className="input"
                  placeholder="e.g. nut allergy"
                  value={m.otherRestriction}
                  onChange={(e) => update(i, { otherRestriction: e.target.value })}
                />
              </Field>
            ) : null}
          </Field>

          <div className="member-row-grid">
            <Field label="Personal budget" hint="optional, $ per person">
              <input
                type="number"
                min={5}
                max={1000}
                className="input"
                placeholder="No limit"
                value={m.budget}
                onChange={(e) => update(i, { budget: e.target.value })}
              />
            </Field>
            <Field label="Must-do activity" hint="the one thing they really want">
              <select className="input" value={m.mustDo} onChange={(e) => update(i, { mustDo: e.target.value })}>
                <option value="">No preference</option>
                {ACTIVITIES.map((a) => (
                  <option key={a} value={a}>
                    {a}
                  </option>
                ))}
              </select>
            </Field>
          </div>
        </div>
      ))}

      <button type="button" className="btn btn-ghost group-add" onClick={add}>
        ➕ Add a friend
      </button>
    </div>
  );
}
