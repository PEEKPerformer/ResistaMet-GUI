import { useEffect, useState } from "react";
import { AppProvider, useApi } from "./app/AppContext";
import { AppRail } from "./app/AppRail";
import { AppRunBar } from "./app/AppRunBar";
import { ShellContext, useNewShell } from "./app/shell";
import { Launch } from "./app/launch/Launch";
import { Startup } from "./app/launch/Startup";
import { useTellSeenOff } from "./app/incidents/useTellSeenOff";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { Frame } from "./frame";
import { runGoing } from "./lib/runState";
import { followTheme } from "./lib/theme";
import { useSession } from "./state/session";
import { useFollowSelfTest } from "./state/selfTest";
import { useFollowTests } from "./state/tests";
import { useUi } from "./state/ui";
import { componentOf } from "./views/registry";
import { Stage } from "./views/shared/Stage";

export default function App() {
  const ui = useUi();

  useEffect(
    () =>
      followTheme(ui.theme, window.matchMedia("(prefers-color-scheme: dark)"), (theme) => {
        document.documentElement.dataset.theme = theme;
      }),
    [ui.theme],
  );

  return (
    <AppProvider fallback={({ error }) => <Startup error={error} />}>
      <Workspace />
    </AppProvider>
  );
}

function Workspace() {
  const ui = useUi();
  const { status } = useSession();
  const shell = useNewShell();
  const [changingOperator, setChangingOperator] = useState(false);
  useTellSeenOff();
  useFollowTests(useApi());
  useFollowSelfTest(useApi());
  const going = runGoing(status);
  useEffect(() => {
    if (going) setChangingOperator(false);
  }, [going]);

  const View = componentOf(ui.view);
  return (
    <ShellContext.Provider value={shell}>
      <Frame
        rail={<AppRail onChangeOperator={() => setChangingOperator(true)} />}
        bar={<AppRunBar stop={shell.stop} commands={shell.commands} />}
        over={<Launch changingOperator={changingOperator} onOperator={() => setChangingOperator(false)} />}
      >
        {/* Around the view only: when one breaks, the run bar with Stop, the
            rail and a question from a run stay. Leaving the view clears it. */}
        <ErrorBoundary scope="this view" key={ui.view} around={(broken) => <Stage>{broken}</Stage>}>
          <View />
        </ErrorBoundary>
      </Frame>
    </ShellContext.Provider>
  );
}
