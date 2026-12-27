// Which cable this bench uses for each lead: the colours of the drawing.

import { LEADS, LEAD_NAME } from "../../instrument/circuit/vdpMoves";
import { CABLE_COLOURS, setCable, useCables } from "../../state/cables";
import styles from "./vdp.module.css";

export function CableColours() {
  const cables = useCables();
  return (
    <fieldset className={styles.cables}>
      <legend>Cables on this bench</legend>
      {LEADS.map((lead) => (
        <label key={lead}>
          <span>{LEAD_NAME[lead]}</span>
          <span className={styles.swatch} style={{ background: cables[lead]?.colour }} data-set={cables[lead] !== undefined} />
          <select value={cables[lead]?.name ?? ""} onChange={(e) => setCable(lead, e.target.value || null)}>
            <option value="">not set</option>
            {CABLE_COLOURS.map(({ name }) => (
              <option key={name}>{name}</option>
            ))}
          </select>
        </label>
      ))}
    </fieldset>
  );
}
