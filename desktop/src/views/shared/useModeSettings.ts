// A measurement tab's settings: the operator's values on top of their profile,
// and what the backend makes of them. The backend resolves the values as they
// change, so Start is only offered for a run it will accept.

import { useCallback, useEffect, useMemo, useState } from "react";
import { useApi } from "../../app/AppContext";
import { FIELD_META, MODE_MODEL, type Mode } from "../../generated/settings";
import type { Resolved } from "../../lib/api";
import { reasonText } from "../../lib/apiError";
import { MODE_TIMING } from "../../lib/fields";
import { askAfterRest } from "../../lib/latestAnswer";
import type { Overrides } from "../../lib/overridesModel";
import { WAITING, type SettingsCheck } from "../../lib/settingsCheck";
import { seedOverrides, setOverride, useOverrides } from "../../state/overrides";
import { useSession } from "../../state/session";
import { useUi } from "../../state/ui";

const REST_MS = 150;

export interface ModeSettings {
  /** The tab's values. */
  overrides: Overrides;
  check: SettingsCheck;
  /** What a run with them would use, and what is wrong with it; null until
   *  the backend answers. */
  resolved: Resolved | null;
  onChange: (key: string, value: unknown) => void;
  /** Read the profile and check again, after a failure. */
  retry: () => void;
}

export function useModeSettings(mode: Mode): ModeSettings {
  const api = useApi();
  const { username } = useUi();
  const { backendReachable } = useSession();
  const overrides = useOverrides(mode);
  const [attempt, setAttempt] = useState(0);
  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  // A backend that is back is asked again; one that is gone is not.
  const reachable = backendReachable !== false;

  // Seed the tab from the profile once per (user, mode). `seeded` names the
  // operator whose profile it has.
  const keys = useMemo(() => [...Object.keys(FIELD_META[MODE_MODEL[mode]] ?? {}), ...MODE_TIMING[mode]], [mode]);
  const [profile, setProfile] = useState<{ user: string; error: string | null } | null>(null);
  useEffect(() => {
    if (!username || !reachable) return;
    // Seed the operator the profile was fetched for: by the time it answers,
    // another may have been selected.
    return askAfterRest(
      () => api.profile(username),
      (stored) => {
        seedOverrides(mode, keys, stored.measurement ?? {}, username);
        setProfile({ user: username, error: null });
      },
      (reason) => setProfile({ user: username, error: reasonText(reason) }),
      0,
    );
  }, [api, username, mode, keys, reachable, attempt]);
  const profileOf = profile?.user === username ? profile : null;
  const seeded = profileOf !== null && profileOf.error === null;

  const [answer, setAnswer] = useState<{ user: string; check: SettingsCheck } | null>(null);
  useEffect(() => {
    if (!username || !seeded || !reachable) return;
    return askAfterRest(
      () => api.resolve(mode, username, overrides, true),
      (resolved) => setAnswer({ user: username, check: { state: "answered", resolved } }),
      (reason) => setAnswer({ user: username, check: { state: "failed", reason: reasonText(reason) } }),
      REST_MS,
    );
  }, [api, mode, username, overrides, seeded, reachable, attempt]);

  // One operator's answer says nothing about another's settings.
  const check: SettingsCheck = profileOf?.error
    ? { state: "failed", reason: `The profile could not be read: ${profileOf.error}` }
    : answer?.user === username
      ? answer.check
      : WAITING;

  const onChange = useCallback((key: string, value: unknown) => setOverride(mode, key, value), [mode]);

  return { overrides, check, resolved: check.state === "answered" ? check.resolved : null, onChange, retry };
}
