// What the Settings dialog sends on Save.

type Sections = Record<string, Record<string, unknown>>;

/** How this computer reaches its instrument: keys of `measurement` that
 *  describe the machine, not the operator. */
export interface Wiring {
  gpib_address: string;
  visa_library: string;
  gpib_interface: string;
}

const WIRING_KEYS: readonly (keyof Wiring)[] = ["gpib_address", "visa_library", "gpib_interface"];

export function wiringOf(measurement: Record<string, unknown> | undefined): Wiring {
  const text = (key: keyof Wiring) => String(measurement?.[key] ?? "").trim();
  return { gpib_address: text("gpib_address"), visa_library: text("visa_library"), gpib_interface: text("gpib_interface") };
}

export function changesWiring(patch: Sections): boolean {
  return WIRING_KEYS.some((key) => key in (patch.measurement ?? {}));
}

export function sameWiring(profile: Sections, wiring: Wiring | null): boolean {
  return wiring !== null && same(wiringOf(profile.measurement), wiring);
}

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

/** The keys of `draft` that differ from the profile as loaded, by section.
 *  Sections with nothing to send are left out. */
export function profilePatch(loaded: Sections, draft: Sections): Sections {
  const patch: Sections = {};
  for (const [section, values] of Object.entries(draft)) {
    // A reply may carry non-section keys (a null, a list); only objects hold settings.
    if (values === null || typeof values !== "object" || Array.isArray(values)) continue;
    const before = loaded[section] ?? {};
    const changed: Record<string, unknown> = {};
    for (const [key, value] of Object.entries(values)) {
      if (!(key in before) || !same(before[key], value)) changed[key] = value;
    }
    if (Object.keys(changed).length > 0) patch[section] = changed;
  }
  return patch;
}

/** `profile` with the values of `patch` in it. */
export function overlaid(profile: Sections, patch: Sections): Sections {
  const next = structuredClone(profile);
  for (const [section, values] of Object.entries(patch)) next[section] = { ...(next[section] ?? {}), ...values };
  return next;
}

/** The draft with the wiring of `stored`, for after Identify has saved it:
 *  unsaved edits elsewhere are kept. */
export function withWiring(draft: Sections, stored: Sections): Sections {
  return overlaid(draft, { measurement: { ...wiringOf(stored.measurement) } });
}
