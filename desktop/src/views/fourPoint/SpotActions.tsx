// What can be done about the spot that is picked: measure it again, leave it
// out of the mean and say why, or correct its name or its place.

import { useState, type FormEvent } from "react";
import { useApi } from "../../app/AppContext";
import type { MapEditRequest, MapSpot } from "../../generated/maps";
import { reasonText } from "../../lib/apiError";
import { unlessChanged } from "../../lib/latestAnswer";
import { editSpot } from "../../state/spotMap";
import { setRedo } from "../../state/spots";
import { Key, NumberField, Reason, TextField } from "../../ui";
import type { FourPoint } from "./useFourPoint";
import styles from "./fourPoint.module.css";

type Doing = "exclude" | "rename" | "move" | null;

/** What it usually was; the words can be changed. */
const REASONS = ["Probe slipped", "Scratch", "Not on the film"];

/** In a small window the row picked can be above the keys for it. */
const intoView = (form: HTMLFormElement | null): void => form?.scrollIntoView({ block: "nearest" });

const focus = (input: HTMLInputElement | null): void => input?.focus();

export function SpotActions({ fp, spot, onDone }: { fp: FourPoint; spot: MapSpot; onDone: () => void }) {
  const api = useApi();
  const [doing, setDoing] = useState<Doing>(null);
  const [text, setText] = useState("");
  const [place, setPlace] = useState<{ x: number | null; y: number | null }>({ x: spot.x_mm ?? null, y: spot.y_mm ?? null });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { owner, mapId, run, state } = fp;

  const change = async (edit: Omit<MapEditRequest, "file">, file = spot.file) => {
    if (owner === null || mapId === null) return;
    setBusy(true);
    setError(null);
    try {
      await editSpot(api, owner.user, mapId, { ...edit, file });
      setDoing(unlessChanged(doing, null));
    } catch (e) {
      setError(reasonText(e));
    } finally {
      setBusy(false);
    }
  };
  const begin = (next: Doing, words = "") => {
    setDoing(next);
    setText(words);
    setError(null);
  };
  const ready = doing === "move" ? place.x !== null && place.y !== null : text.trim() !== "";
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!ready || busy) return;
    if (doing === "exclude") void change({ action: "exclude", reason: text.trim() });
    if (doing === "rename") void change({ action: "rename", label: text.trim() });
    if (doing === "move") void change({ action: "move", x_mm: place.x, y_mm: place.y });
  };
  const redoing = state.redo?.index === spot.index;
  const redo = () =>
    setRedo(redoing ? null : { index: spot.index, label: spot.label }, typeof spot.x_mm === "number" && typeof spot.y_mm === "number" ? { x_mm: spot.x_mm, y_mm: spot.y_mm } : null);
  const name = spot.label === `Spot ${spot.index}` ? spot.label : `Spot ${spot.index}, ${spot.label}`;

  return (
    <form ref={intoView} className={styles.actions} onSubmit={submit} aria-label={name}>
      {doing === null ? (
        <>
          <b>{name}</b>
          <Key size="small" disabled={run.locked} onClick={redo}>
            {redoing ? "Not again" : "Redo"}
          </Key>
          {spot.excluded ? (
            <Key size="small" disabled={busy} onClick={() => void change({ action: "restore" })}>
              Count it again
            </Key>
          ) : (
            <Key size="small" onClick={() => begin("exclude")}>
              Leave out
            </Key>
          )}
          {spot.superseded?.[0] ? (
            <Key size="small" disabled={busy} onClick={() => void change({ action: "use" }, spot.superseded![0])}>
              Use the run before
            </Key>
          ) : null}
          <Key size="small" onClick={() => begin("rename", spot.label)}>
            Rename
          </Key>
          <Key size="small" onClick={() => begin("move")}>
            Move
          </Key>
          <Key size="small" onClick={onDone}>
            Close
          </Key>
          <History spot={spot} />
        </>
      ) : (
        <>
          {doing === "exclude" ? <TextField label={`Why leave out spot ${spot.index}?`} value={text} onChange={setText} figures={20} inputRef={focus} /> : null}
          {doing === "rename" ? <TextField label={`Name of spot ${spot.index}`} value={text} onChange={setText} figures={16} inputRef={focus} /> : null}
          {doing === "move" ? (
            <>
              <NumberField label="Was at x" unit="mm" value={place.x} nullable figures={5} onChange={(x) => setPlace({ ...place, x })} />
              <NumberField label="y" unit="mm" value={place.y} nullable figures={5} onChange={(y) => setPlace({ ...place, y })} />
            </>
          ) : null}
          <Key type="submit" disabled={!ready || busy}>
            {doing === "exclude" ? "Leave out" : doing === "rename" ? "Rename" : "Move"}
          </Key>
          <Key onClick={() => setDoing(null)}>Cancel</Key>
          {doing === "exclude" ? (
            <div className={styles.usual}>
              {REASONS.map((reason) => (
                <Key key={reason} size="small" onClick={() => setText(reason)}>
                  {reason}
                </Key>
              ))}
            </div>
          ) : null}
        </>
      )}
      {error ? <Reason>Not saved. {error}</Reason> : null}
    </form>
  );
}

/** Who left it out and when, and what was measured here before. */
function History({ spot }: { spot: MapSpot }) {
  const { excluded, superseded = [] } = spot;
  const said = [
    spot.file,
    excluded ? `Left out by ${excluded.by}, ${excluded.at.slice(0, 16).replace("T", " ")}. Its readings stay in its file.` : null,
    superseded.length > 0 ? `Measured ${superseded.length + 1} times; this run counts.` : null,
  ];
  const text = said.filter(Boolean).join(" ");
  return text ? <span className={styles.quiet}>{text}</span> : null;
}
