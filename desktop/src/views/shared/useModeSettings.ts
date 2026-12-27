// A measurement tab's settings: the operator's values on top of their profile,
// and what the backend makes of them. The backend resolves the values as they
// change, so Start is only offered for a run it will accept.

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useApi } from "../../app/AppContext";
import { FIELD_META, MODE_MODEL, type Mode } from "../../generated/settings";
import type { Resolved } from "../../lib/api";
import { MODE_TIMING } from "../../lib/fields";
import type { Overrides } from "../../lib/overridesModel";
import { seedOverrides, setOverride, useOverrides } from "../../state/overrides";
import { useUi } from "../../state/ui";

const REST_MS = 150;

export interface ModeSettings {
  /** The tab's values. */
  overrides: Overrides;
  /** What a run with them would use, and what is wrong with it; null until
   *  the backend answers. */
  resolved: Resolved | null;
  onChange: (key: string, value: unknown) => void;
}

export function useModeSettings(mode: Mode): ModeSettings {
  const api = useApi();
  const { username } = useUi();
  const overrides = useOverrides(mode);
  const [resolved, setResolved] = useState<Resolved | null>(null);

  // Seed the tab from the profile once per (user, mode).
  const keys = useMemo(() => [...Object.keys(FIELD_META[MODE_MODEL[mode]] ?? {}), ...MODE_TIMING[mode]], [mode]);
  useEffect(() => {
    if (!username) return;
    // Seed the operator the profile was fetched for: by the time it answers,
    // another may have been selected.
    api
      .profile(username)
      .then((profile) => seedOverrides(mode, keys, profile.measurement ?? {}, username))
      .catch(() => undefined);
  }, [api, username, mode, keys]);

  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => {
    if (!username) return;
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => {
      api
        .resolve(mode, username, overrides, true)
        .then(setResolved)
        .catch(() => setResolved(null));
    }, REST_MS);
    return () => {
      if (timer.current) clearTimeout(timer.current);
    };
  }, [api, mode, username, overrides]);

  const onChange = useCallback((key: string, value: unknown) => setOverride(mode, key, value), [mode]);

  return { overrides, resolved, onChange };
}
