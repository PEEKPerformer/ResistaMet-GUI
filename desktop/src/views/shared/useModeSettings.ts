// A measurement tab's settings: the operator's values on top of their profile,
// or on top of the test's over their profile, and what the backend makes of
// them. The backend resolves the values as they
// change, so Start is only offered for a run it will accept.

import { useCallback, useEffect, useMemo, useState } from "react";
import { useApi } from "../../app/AppContext";
import { FIELD_META, MODE_MODEL, type Mode } from "../../generated/settings";
import type { Resolved } from "../../lib/api";
import { reasonText } from "../../lib/apiError";
import { MODE_TIMING } from "../../lib/fields";
import { askAfterRest } from "../../lib/latestAnswer";
import { broughtBy, inputsOf, settingsOf } from "../../lib/namedTest";
import { changedCount, type Overrides } from "../../lib/overridesModel";
import { WAITING, type SettingsCheck } from "../../lib/settingsCheck";
import { followProfile, resetOverrides, setOverride, useOverrides } from "../../state/overrides";
import { useProfileRevision } from "../../state/profileRevision";
import { useSession } from "../../state/session";
import { useUi, type View } from "../../state/ui";
import { useListedTest, type RunTest } from "./runTest";

const REST_MS = 150;

export interface ModeSettings {
  /** The tab's name: the mode's, or the test's. */
  tab: View;
  /** The named test this screen carries out, or null for a manual run. */
  test: RunTest | null;
  /** The tab's values: a run is started with them. */
  overrides: Overrides;
  /** The values the tab started from: the operator's stored ones, with the
   *  test's over them; null until they are read. */
  profile: Overrides | null;
  check: SettingsCheck;
  /** `check` is of the values before the last change: the next is on its way. */
  checking: boolean;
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
  const { backendReachable, instrument } = useSession();
  const listed = useListedTest();
  const definition = listed?.definition ?? null;
  const tab: View = definition === null ? mode : `test:${definition.id}`;
  const overrides = useOverrides(tab);
  const typed = useOverrides(`${tab} inputs`);
  const test = useMemo<RunTest | null>(() => {
    if (listed === null || definition === null) return null;
    const inputs = inputsOf(definition, typed);
    const onInput = (name: string, value: unknown) => setOverride(`${tab} inputs`, name, value);
    return { listed, definition, inputs, onInput, request: { id: definition.id, version: definition.version, inputs } };
  }, [listed, definition, typed, tab]);
  const [attempt, setAttempt] = useState(0);
  const revision = useProfileRevision();
  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  // A backend that is back is asked again; one that is gone is not.
  const reachable = backendReachable !== false;

  // What was not changed on the tab follows the profile: read when the view
  // opens, and again after this window has saved to it.
  const keys = useMemo(
    () => [...new Set([...Object.keys(FIELD_META[MODE_MODEL[mode]] ?? {}), ...MODE_TIMING[mode], ...(definition ? settingsOf(definition) : [])])],
    [mode, definition],
  );
  const [profile, setProfile] = useState<{ user: string; measurement: Overrides; error: string | null } | null>(null);
  useEffect(() => {
    if (!username || !reachable) return;
    return askAfterRest(
      () => api.profile(username),
      (stored) => {
        const measurement = { ...stored.measurement, ...(definition && broughtBy(definition)) };
        followProfile(tab, keys, measurement, username);
        setProfile({ user: username, measurement, error: null });
      },
      (reason) => setProfile({ user: username, measurement: {}, error: reasonText(reason) }),
      0,
    );
  }, [api, username, tab, definition, keys, reachable, attempt, revision]);
  const profileOf = profile?.user === username ? profile : null;
  const seeded = profileOf !== null && profileOf.error === null;

  const [answer, setAnswer] = useState<{ user: string; of: readonly Overrides[]; check: SettingsCheck } | null>(null);
  // What a lost sense lead can do depends on the model, which may answer only
  // after the settings were first checked.
  const model = instrument && `${instrument.address} ${instrument.model}`;
  const entered = useMemo(() => [overrides, typed], [overrides, typed]);
  useEffect(() => {
    if (!username || !seeded || !reachable) return;
    return askAfterRest(
      () => api.resolve(mode, username, overrides, true, test?.request),
      (resolved) => setAnswer({ user: username, of: entered, check: { state: "answered", resolved } }),
      (reason) => setAnswer({ user: username, of: entered, check: { state: "failed", reason: reasonText(reason) } }),
      REST_MS,
    );
  }, [api, mode, username, overrides, entered, test, seeded, reachable, attempt, revision, model]);

  // One operator's answer says nothing about another's settings.
  const check: SettingsCheck = profileOf?.error
    ? { state: "failed", reason: `The profile could not be read: ${profileOf.error}` }
    : answer?.user === username
      ? answer.check
      : WAITING;

  const onChange = useCallback((key: string, value: unknown) => setOverride(tab, key, value), [tab]);

  const [resets, setResets] = useState(0);
  const reset = () => {
    if (!seeded) return;
    resetOverrides(tab, keys, profileOf.measurement, profileOf.user);
    setResets((n) => n + 1);
  };

  return {
    tab,
    test,
    overrides,
    profile: seeded ? profileOf.measurement : null,
    check,
    checking: answer !== null && check === answer.check && answer.of !== entered,
    resolved: check.state === "answered" ? check.resolved : null,
    onChange,
    retry,
    changed: seeded ? changedCount(overrides, profileOf.measurement) : 0,
    reset,
    resets,
  };
}
