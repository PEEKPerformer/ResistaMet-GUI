// What runs have written: the files, and a preview of one.

import { useEffect, useRef, useState } from "react";
import { useApi } from "../../app/AppContext";
import { ApiError, type ResultFile } from "../../lib/api";
import { parseResistametCsv, type ParsedCsv } from "../../lib/csv";
import { useUi } from "../../state/ui";
import { Notice } from "../../components/ui";
import { Stage } from "../shared/Stage";
import { FileList } from "./FileList";
import { FilePreview } from "./FilePreview";
import styles from "./ResultsView.module.css";

interface Opened {
  file: ResultFile;
  parsed: ParsedCsv | null;
  error: string | null;
}

/** What the backend can read back as a run's CSV. */
const READABLE = /\.(csv|csv\.gz|h5)$/;

export function ResultsView() {
  const api = useApi();
  const { username } = useUi();
  const [opened, setOpened] = useState<Opened | null>(null);

  // Another operator's list is showing: the open file is not on it.
  useEffect(() => setOpened(null), [username]);

  // Replies can arrive out of order, and a large file is slow. Only the
  // reply to the latest click may fill the preview, or one file's data is
  // shown under another file's name.
  const latest = useRef(0);
  const open = (file: ResultFile) => {
    const request = ++latest.current;
    const show = (parsed: ParsedCsv | null, error: string | null) => {
      if (request === latest.current) setOpened({ file, parsed, error });
    };
    show(null, null);
    if (!READABLE.test(file.name)) return;
    api
      .resultFile(file.path)
      .then((text) => show(parseResistametCsv(text), null))
      .catch((e: unknown) => show(null, e instanceof ApiError ? e.detail : String(e)));
  };

  return (
    <Stage flush>
      <div className={styles.view}>
        <FileList username={username} selected={opened?.file.path ?? null} onOpen={open} />
        <div className={styles.preview}>
          {opened === null ? (
            <div className={styles.empty}>Pick a file to preview it.</div>
          ) : opened.error !== null ? (
            <Notice tone="danger">
              {opened.file.name}: {opened.error}
            </Notice>
          ) : opened.parsed !== null ? (
            <FilePreview key={opened.file.path} file={opened.file} parsed={opened.parsed} />
          ) : READABLE.test(opened.file.name) ? (
            <div className={styles.empty}>Reading {opened.file.name}…</div>
          ) : (
            <Notice tone="info">{opened.file.name} cannot be previewed. The same run's .csv can.</Notice>
          )}
        </div>
      </div>
    </Stage>
  );
}
