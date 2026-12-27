// A request the backend refused, or did not answer (status 0).

import type { ConnectionDiagnosis } from "../generated/session";

export class ApiError extends Error {
  readonly status: number;
  /** The backend's reason, as text for the operator. */
  readonly detail: string;
  /** What is wrong and what to check, when the instrument was not reached. */
  readonly diagnosis: ConnectionDiagnosis | null;

  constructor(status: number, detail: string, diagnosis: ConnectionDiagnosis | null = null) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
    this.diagnosis = diagnosis;
  }
}

/** What to show for anything thrown while asking the backend. */
export function reasonText(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}
