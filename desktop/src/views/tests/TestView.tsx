// A named test's screen: its mode's own, inside the test. A test has no screen
// of its own, so one added to the backend needs none here.

import { useEffect, type ComponentType } from "react";
import type { Mode } from "../../generated/settings";
import { noteOpened, useTests } from "../../state/tests";
import { setView, useUi } from "../../state/ui";
import { Key, Notice } from "../../ui";
import { RunTestContext } from "../shared/runTest";
import { Stage } from "../shared/Stage";

export function TestView({ screenOf }: { screenOf: (mode: Mode) => ComponentType }) {
  const { view, username } = useUi();
  const { user, list, problem } = useTests();
  const id = view.slice("test:".length);
  useEffect(() => noteOpened(id), [id]);

  const listed = list?.tests.find(({ definition }) => definition.id === id);
  if (!listed) {
    return (
      <Stage>
        {problem ? <Notice tone="alarm" title={`The tests could not be read. ${problem}`} /> : null}
        {list !== null && user === username ? (
          <Notice tone="attention" title={`${username} has no test of this name.`} action={<Key onClick={() => setView("tests")}>All tests</Key>} />
        ) : null}
      </Stage>
    );
  }
  const Screen = screenOf(listed.definition.mode);
  return (
    <RunTestContext value={listed}>
      <Screen />
    </RunTestContext>
  );
}
