// What the backend says the next spot would come to: how its rows would get
// Rs, and what its place does to it. Asked again when the settings or the
// place have rested.

import { useEffect, useMemo, useState } from "react";
import { useApi } from "../../app/AppContext";
import type { SpotPreflight } from "../../generated/maps";
import { askAfterRest } from "../../lib/latestAnswer";
import type { Point } from "../../lib/map/geometry";
import { preflightBody } from "../../lib/map/spotPreflight";
import type { Overrides } from "../../lib/overridesModel";

const REST_MS = 200;

export interface SpotCheck {
  /** The last answer; null before one, and for settings Start would refuse. */
  answer: SpotPreflight | null;
  /** It is about these settings and this place, and not those before them. */
  current: boolean;
}

export function useSpotCheck(user: string | null, overrides: Overrides, at: Point | null): SpotCheck {
  const api = useApi();
  const question = useMemo(
    () => (user === null ? null : JSON.stringify(preflightBody(user, overrides, at && { x_mm: at.x, y_mm: at.y }))),
    [user, overrides, at],
  );
  const [found, setFound] = useState<{ question: string; answer: SpotPreflight | null } | null>(null);
  useEffect(() => {
    if (question === null) return;
    return askAfterRest(
      () => api.spotPreflight(JSON.parse(question)),
      (answer) => setFound({ question, answer }),
      () => setFound({ question, answer: null }),
      REST_MS,
    );
  }, [api, question]);
  return { answer: found?.answer ?? null, current: found !== null && found.question === question };
}
