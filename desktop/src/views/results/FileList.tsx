// The data files, newest first: searched and paged by the backend, so a
// folder of any size can be reached to its end.

import { useCallback, useEffect, useRef, useState } from "react";
import { useApi } from "../../app/AppContext";
import { ApiError, type ResultFile, type ResultPage } from "../../lib/api";
import { Icons } from "../../components/icons";
import { Button, Input, Notice, Panel } from "../../components/ui";
import styles from "./ResultsView.module.css";

interface Props {
  username: string | null;
  selected: string | null;
  onOpen: (file: ResultFile) => void;
}

const SEARCH_DELAY_MS = 200;

export function FileList({ username, selected, onOpen }: Props) {
  const api = useApi();
  const [onlyMine, setOnlyMine] = useState(true);
  const [search, setSearch] = useState("");
  const [page, setPage] = useState<ResultPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const user = onlyMine ? username : null;

  // Only the reply to the latest request may change the list.
  const latest = useRef(0);
  const load = useCallback(
    (after: ResultPage | null) => {
      const request = ++latest.current;
      setLoading(true);
      api
        .results({ user, search, offset: after?.files.length ?? 0 })
        .then((next) => {
          if (request !== latest.current) return;
          // A file written since the last page was read moves the rest down
          // by one, and the next page starts with one already listed.
          const listed = new Set(after?.files.map((file) => file.path));
          setPage({ ...next, files: [...(after?.files ?? []), ...next.files.filter((file) => !listed.has(file.path))] });
          setError(null);
        })
        .catch((e: unknown) => {
          if (request !== latest.current) return;
          setError(e instanceof ApiError ? e.detail : String(e));
          // What is listed may be another search's, or another operator's.
          if (after === null) setPage(null);
        })
        .finally(() => {
          if (request === latest.current) setLoading(false);
        });
    },
    [api, user, search],
  );

  useEffect(() => {
    const timer = setTimeout(() => load(null), search ? SEARCH_DELAY_MS : 0);
    return () => clearTimeout(timer);
  }, [load, search]);

  const files = page?.files ?? [];
  const missing = page?.missing ?? [];

  return (
    <Panel
      className={styles.list}
      bodyClassName={styles.listBody}
      title="Files"
      actions={
        <div className={styles.listActions}>
          <label className={styles.mine}>
            <input type="checkbox" checked={onlyMine} onChange={(e) => setOnlyMine(e.target.checked)} />
            only {username ?? "me"}
          </label>
          <Button size="sm" variant="ghost" onClick={() => load(null)} disabled={loading}>
            Refresh
          </Button>
        </div>
      }
    >
      <Input type="search" placeholder="Search names" aria-label="Search file names" value={search} onChange={(e) => setSearch(e.target.value)} />
      {error ? <Notice tone="danger">The files could not be listed: {error}</Notice> : null}
      {missing.length > 0 ? <Notice tone="warn">Not found: {missing.join(", ")}</Notice> : null}
      {page === null && error === null ? <div className={styles.muted}>Loading…</div> : null}
      {page !== null && files.length === 0 ? <div className={styles.muted}>{search ? "No file has that in its name." : "No runs yet."}</div> : null}
      <div className={styles.files}>
        {files.map((file) => (
          <button key={file.path} type="button" className={styles.file} data-selected={selected === file.path} onClick={() => onOpen(file)}>
            <Icons.folder size={14} />
            <span className={styles.fileName}>{file.name}</span>
            <span className={styles.fileMeta}>
              {file.user ?? "—"} · {formatSize(file.size)} · {new Date(file.modified * 1000).toLocaleString()}
            </span>
          </button>
        ))}
        {page !== null && files.length < page.total ? (
          <div className={styles.more}>
            {files.length} of {page.total}
            <Button size="sm" onClick={() => load(page)} disabled={loading}>
              Show more
            </Button>
          </div>
        ) : null}
      </div>
      {page !== null ? (
        <div className={styles.root}>
          <span className="mono">{page.root}</span>
        </div>
      ) : null}
    </Panel>
  );
}

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} kB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}
