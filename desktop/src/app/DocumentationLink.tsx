// A link to the documentation. In the app the shell opens it in the person's
// browser: the window itself never leaves its page.

import { useState, type MouseEvent, type ReactNode } from "react";
import { DOCUMENTATION } from "../lib/documentation";
import { inTauri, invokeShell } from "../shell/tauri";
import styles from "./DocumentationLink.module.css";

export function DocumentationLink({ place = "", children }: { place?: string; children: ReactNode }) {
  const [failed, setFailed] = useState(false);
  const address = `${DOCUMENTATION}${place}`;
  const open = (event: MouseEvent) => {
    if (!inTauri()) return;
    event.preventDefault();
    setFailed(false);
    void invokeShell("open_documentation", { place }).catch(() => setFailed(true));
  };
  return (
    <>
      <a className={styles.link} href={address} target="_blank" rel="noreferrer" onClick={open}>
        {children}
      </a>
      {failed ? <span className={styles.address}> The browser did not open: {address}</span> : null}
    </>
  );
}
