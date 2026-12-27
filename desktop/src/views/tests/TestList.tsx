// Every test there is, to open, rename and take off: a page of its own, for
// the rail has room for few, and a section of Settings.

import { useState } from "react";
import type { Listed } from "../../generated/tests";
import { MODE_LABEL } from "../../lib/fields";
import { useTests } from "../../state/tests";
import { setView, useUi } from "../../state/ui";
import { Notice, Reason, Table, TextField, type Column } from "../../ui";
import { OwnTest, whose } from "./TestPage";
import styles from "./tests.module.css";

const COLUMNS: readonly Column<Listed>[] = [
  { id: "title", head: "Test", text: true, cell: ({ definition }) => definition.title },
  { id: "purpose", head: "For", text: true, minor: true, cell: ({ definition }) => definition.purpose },
  { id: "mode", head: "Mode", text: true, cell: ({ definition }) => MODE_LABEL[definition.mode] },
  { id: "whose", head: "Whose", text: true, cell: (listed) => whose(listed) || "ships with ResistaMet" },
  {
    id: "off",
    head: "",
    text: true,
    // A press here is not one on the row, which opens the test.
    cell: (listed) => (listed.scope === "built-in" ? null : <div onClick={(e) => e.stopPropagation()}><OwnTest listed={listed} /></div>),
  },
];

export function TestList() {
  const { list, problem } = useTests();
  const { username } = useUi();
  const [words, setWords] = useState("");
  const wanted = words.toLowerCase().split(/\s+/).filter(Boolean);
  const tests = (list?.tests ?? []).filter(({ definition, saved_by }) => {
    const text = `${definition.title} ${definition.purpose} ${MODE_LABEL[definition.mode]} ${saved_by ?? ""}`.toLowerCase();
    return wanted.every((word) => text.includes(word));
  });
  return (
    <div className={styles.all}>
      <TextField label="Search" value={words} onChange={setWords} />
      {problem ? <Notice tone="alarm" title={`The tests could not be read. ${problem}`} /> : null}
      {list?.unreadable.map(({ id, reason }) => (
        <Reason key={id}>
          {id.replace(/_/g, " ")} cannot be used: {reason}
        </Reason>
      ))}
      <Table
        label={`Tests ${username ?? ""} can choose`}
        columns={COLUMNS}
        rows={tests}
        rowKey={({ definition }) => definition.id}
        onSelect={({ definition }) => setView(`test:${definition.id}`)}
        empty="None of this name."
      />
    </div>
  );
}
