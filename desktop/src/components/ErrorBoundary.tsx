// A render error must never leave an operator looking at a blank window with
// an instrument running. The measurement lives in the backend process and is
// unaffected; what the operator needs is to know that, to see what broke, and
// a way back to the Stop button. Boundaries sit around the whole app, around
// each view, so that the run bar outlives a broken one, and around the settings
// dialog body, so a broken section closes with the dialog.

import { Component, type ErrorInfo, type ReactNode } from "react";
import { Base, Key, Notice } from "../ui";

interface Props {
  children: ReactNode;
  /** Where this boundary sits, for the message: "the settings dialog". */
  scope: string;
  /** Offered instead of a reload when the parent can recover (close the dialog). */
  onDismiss?: (() => void) | undefined;
  /** What to draw the message in, where a bare one would be out of place. */
  around?: ((message: ReactNode) => ReactNode) | undefined;
}

interface State {
  error: Error | null;
}

export class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error(`render error in ${this.props.scope}`, error, info.componentStack);
  }

  render(): ReactNode {
    const { error } = this.state;
    if (error === null) return this.props.children;
    const { scope, onDismiss, around = (message) => <Base>{message}</Base> } = this.props;
    const reload = <Key onClick={() => window.location.reload()}>Reload the window</Key>;
    return around(
      <Notice
        tone="alarm"
        title={`Display error in ${scope}`}
        action={
          <>
            {onDismiss ? <Key onClick={onDismiss}>Close</Key> : null}
            {reload}
          </>
        }
      >
        {error.message}. A run is not affected: it is the backend's, not this window's.
      </Notice>,
    );
  }
}
