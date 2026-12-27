// The maps of this film that are already on disk, to look at or go on with.

import { useEffect, useState } from "react";
import { useApi } from "../../app/AppContext";
import type { MapEntry, SpotMap } from "../../generated/maps";
import { reasonText } from "../../lib/apiError";
import { toSignificant } from "../../lib/format";
import type { MapOwner } from "../../lib/map/mapId";
import { readout } from "../../lib/readout";
import { openMap, startNewMap } from "../../state/spots";
import { Key, Reason, Table, type Column } from "../../ui";
import styles from "./fourPoint.module.css";

export interface EarlierMaps {
  entries: readonly MapEntry[];
  problem: string | null;
}

/** Asked again when the sample is another one, and whenever the map on the
 *  display is another or has changed: the list must not say otherwise. */
export function useEarlierMaps(owner: MapOwner | null, shown: SpotMap | null): EarlierMaps {
  const api = useApi();
  const sample = owner?.sample.trim() ?? "";
  const user = owner?.user ?? null;
  const of = JSON.stringify([user, sample]);
  const [found, setFound] = useState<{ of: string; entries: MapEntry[]; problem: string | null } | null>(null);
  useEffect(() => {
    if (user === null || sample === "") return;
    let wanted = true;
    // While a name is typed every letter is another sample.
    const timer = setTimeout(() => {
      api.maps(user, sample).then(
        (entries) => wanted && setFound({ of, entries, problem: null }),
        (reason: unknown) => wanted && setFound({ of, entries: [], problem: reasonText(reason) }),
      );
    }, 300);
    return () => {
      wanted = false;
      clearTimeout(timer);
    };
  }, [api, user, sample, of, shown]);
  return found?.of === of ? found : { entries: [], problem: null };
}

const when = (at: string | null | undefined): string => (at ? at.slice(0, 16).replace("T", " ") : "");

export function EarlierMapsList({ maps, owner, current, locked }: { maps: EarlierMaps; owner: MapOwner; current: string | null; locked: boolean }) {
  const { entries, problem } = maps;
  const columns: Column<MapEntry>[] = [
    { id: "when", head: "Last spot", text: true, cell: ({ last_at }) => when(last_at) },
    { id: "spots", head: "Spots", cell: ({ spots, excluded }) => `${spots ?? 0}${excluded ? `, ${excluded} out` : ""}` },
    { id: "rs", head: "Rs", cell: ({ rs }) => (typeof rs.mean === "number" ? readout({ value: rs.mean, u: rs.u }, "Ω/sq", 4).text : "–") },
    { id: "sd", head: "SD", minor: true, cell: ({ rs }) => (typeof rs.rsd_pct === "number" ? `${toSignificant(rs.rsd_pct, 2)} %` : "") },
    {
      id: "go",
      head: "",
      cell: ({ map_id: mapId }) =>
        mapId === current ? (
          "on the display"
        ) : (
          <Key size="small" disabled={locked} aria-label={`Continue the map of ${when(entries.find((entry) => entry.map_id === mapId)?.last_at)}`} onClick={() => openMap({ ...owner, mapId })}>
            Continue
          </Key>
        ),
    },
  ];
  return (
    <section className={styles.earlier} aria-label="Maps of this film">
      <header>
        <h2>Maps of {owner.sample.trim()}</h2>
        {current === null ? <span className={styles.quiet}>The next spot starts a new one.</span> : null}
        {current === null ? null : (
          // Nothing is lost by it, so nothing is asked: every spot is on disk,
          // and the map stays in this list.
          <Key size="small" disabled={locked} onClick={startNewMap}>
            New map
          </Key>
        )}
      </header>
      {problem ? <Reason>Not read: {problem}</Reason> : null}
      <Table label="Maps" columns={columns} rows={entries} rowKey={(entry) => entry.map_id} selected={current ?? undefined} />
    </section>
  );
}
