// A measurement tab's settings: the operator's values on top of their profile,
// and what the backend makes of them. The backend resolves the values as they
// change, so Start is only offered for a run it will accept.

import { useCallback, useEffect, useMemo, useState } from "react";
import { useApi } from "../../app/AppContext";
import { FIELD_META, MODE_MODEL, type Mode } from "../../generated/settings";
import type { Resolved } from "../../lib/api";
import { reasonText } from "../../lib/apiError";
import { MODE_TIMING } from "../../lib/fields";
import { asSent } from "../../lib/cableNull";
import { askAfterRest } from "../../lib/latestAnswer";
import { changedCount, type Overrides } from "../../lib/overridesModel";
import { WAITING, type SettingsCheck } from "../../lib/settingsCheck";
import { followProfile, resetOverrides, setOverride, useOverrides } from "../../state/overrides";
import { useProfileRevision } from "../../state/profileRevision";
import { useSession } from "../../state/session";
import { useUi } from "../../state/ui";

const REST_MS = 150;

export interface ModeSettings {
  /** The tab's values, as a run is started with them. */
  overrides: Overrides;
  /** The operator's stored values, which the tab started from; null until
   *  they are read. */
  profile: Overrides | null;
  check: SettingsCheck;
  /** What a run with them would use, and what is wrong with it; null until
   *  the backend answers. */
  resolved: Resolved | null;
  onChange: (key: string, value: unknown) => void;
  /** Read the profile and check again, after a failure. */
  retry: () => void;
  /** How many of the tab's values are not the profile's. */
  changed: number;
  /** Put the tab back to the profile. */
  reset: () => void;
  /** Counts the resets: text a field refused goes with the rest. */
  resets: number;
}

export function useModeSettings(mode: Mode): ModeSettings {
  const api = useApi();
  const { username } = useUi();
  const { backendReachable } = useSession();
  const tab = useOverrides(mode);
  const overrides = useMemo(() => asSent(tab), [tab]);
  const [attempt, setAttempt] = useState(0);
  const revision = useProfileRevision();
  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  // A backend that is back is asked again; one that is gone is not.
  const reachable = backendReachable !== false;

  // What was not changed on the tab follows the profile: read when the view
  // opens, and again after this window has saved to it.
  const keys = useMemo(() => [...Object.keys(FIELD_META[MODE_MODEL[mode]] ?? {}), ...MODE_TIMING[mode]], [mode]);
  const [profile, setProfile] = useState<{ user: string; measurement: Overrides; error: string | null } | null>(null);
  useEffect(() => {
    if (!username || !reachable) return;
    return askAfterRest(
      () => api.profile(username),
      (stored) => {
        const measurement = stored.measurement ?? {};
        followProfile(mode, keys, measurement, username);
        setProfile({ user: username, measurement, error: null });
      },
      (reason) => setProfile({ user: username, measurement: {}, error: reasonText(reason) }),
      0,
    );
  }, [api, username, mode, keys, reachable, attempt, revision]);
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
  }, [api, mode, username, overrides, seeded, reachable, attempt, revision]);

  // One operator's answer says nothing about another's settings.
  const check: SettingsCheck = profileOf?.error
    ? { state: "failed", reason: `The profile could not be read: ${profileOf.error}` }
    : answer?.user === username
      ? answer.check
      : WAITING;

  const onChange = useCallback((key: string, value: unknown) => setOverride(mode, key, value), [mode]);

  const [resets, setResets] = useState(0);
  const reset = () => {
    if (!seeded) return;
    resetOverrides(mode, keys, profileOf.measurement, profileOf.user);
    setResets((n) => n + 1);
  };

  return {
    overrides,
    profile: seeded ? profileOf.measurement : null,
    check,
    resolved: check.state === "answered" ? check.resolved : null,
    onChange,
    retry,
    changed: seeded ? changedCount(tab, profileOf.measurement) : 0,
    reset,
    resets,
  };
}
