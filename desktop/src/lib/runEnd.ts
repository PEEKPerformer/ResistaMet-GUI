// How a run ended, in a few words.

export function endLabel({ reason, ok }: { reason: string; ok: boolean }): string {
  if (reason === "completed") return ok ? "Done" : "ended: completed, with errors";
  return `ended: ${reason.replace(/_/g, " ")}`;
}
