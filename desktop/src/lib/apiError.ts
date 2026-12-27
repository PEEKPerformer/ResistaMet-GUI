// A request the backend refused, or did not answer (status 0).

export class ApiError extends Error {
  readonly status: number;
  /** The backend's reason, as text for the operator. */
  readonly detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

/** What to show for anything thrown while asking the backend. */
export function reasonText(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}
