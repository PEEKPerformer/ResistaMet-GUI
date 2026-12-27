// How an operator's files are written, and where on this computer they land.

import { useEffect, useState } from "react";
import { useApi } from "../../app/AppContext";
import { FILES, OUTPUT } from "../../lib/profileFields";
import { useForm } from "./form";
import { FieldSection } from "./Section";
import styles from "./settings.module.css";

export function Files() {
  const api = useApi();
  const { state } = useForm();
  const { username, stored } = state;
  // The backend's own answer, to what is stored: it is the one that writes.
  const folder = stored?.file?.data_directory;
  const [root, setRoot] = useState<string | null>(null);
  useEffect(() => {
    let stale = false;
    api.resultsDirectory(username).then(
      (reply) => stale || setRoot(reply.root),
      () => stale || setRoot(null),
    );
    return () => {
      stale = true;
    };
  }, [api, username, folder]);
  return (
    <FieldSection
      title="Files"
      note="Every row is on the disk as it is measured, in every format."
      groups={[
        { stored: "output", model: "OutputSettings", specs: OUTPUT },
        { stored: "file", model: "FileSettings", specs: FILES },
      ]}
    >
      {root ? (
        <p>
          {username} has a folder in <span className={styles.path}>{root}</span>
        </p>
      ) : null}
    </FieldSection>
  );
}
