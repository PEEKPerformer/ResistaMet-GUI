// Data files as runs leave them, for specs of the record. The number in the
// end block is chosen and is not the mean of the rows, so that a screen that
// worked it out again would show another.

export interface Recorded {
  sample: string;
  /** Unix seconds. */
  at: number;
  operator?: string;
  mean?: number;
  u?: number;
  /** A placement of a film. */
  spot?: { film: string; index: number };
  /** The run was cut off: no end block. */
  cutOff?: boolean;
}

export interface RecordedFile {
  name: string;
  text: string;
}

const block = (entries: Record<string, string | number>): string[] => Object.entries(entries).map(([key, value]) => `# ${key}: ${value}`);

const RESISTANCE = {
  mode: "resistance",
  tag: "R",
  columns: "elapsed_s,V_meas,I_meas,R_ohm,R_unc_ohm,compliance,event",
  rows: ["0.1,0.1,0.001,700,0.06,OK,", "0.2,0.1,0.001,702,0.06,OK,", "0.3,0.1,0.001,704,0.06,OK,"],
};

const FOUR_POINT = {
  mode: "four_point",
  tag: "4PP",
  columns: "elapsed_s,V,I,V_over_I,Rs_ohm_sq,rho_ohm_cm,sigma_S_cm,V_unc_V,I_unc_A,compliance,event",
  rows: ["0.1,0.1,0.001,100,700,nan,nan,1e-5,3e-7,OK,"],
};

export function recordedRun({ sample, at, operator = "Ada", mean = 100, u = 0.05, spot, cutOff = false }: Recorded): RecordedFile {
  const { mode, tag, columns, rows } = spot ? FOUR_POINT : RESISTANCE;
  const result: Record<string, string | number> = spot
    ? { "spot_stats.n": 20, "spot_stats.n_excluded": 0, "spot_stats.rs.n": 20, "spot_stats.rs.mean": mean, "spot_stats.rs.sd": 0.2, "spot_stats.rs.u_total": u }
    : { "statistics.n": 20, "statistics.n_excluded": 0, "statistics.r.n": 20, "statistics.r.mean": mean, "statistics.r.sd": 0.2, "statistics.r.u_inst": u };
  const lines = [
    ...block({ resistamet_format_version: "2.0", user: operator, sample, mode, "params.voltage_compliance_V": 5.0 }),
    ...(spot ? block({ "spot.map_id": spot.film, "spot.index": spot.index, "spot.label": `spot ${spot.index}` }) : []),
    columns,
    ...rows,
    ...(cutOff ? [] : ["# --- run completed ---", ...block({ end_reason: "user_stop", total_samples: 20, duration_s: 2.0, ...result })]),
  ];
  return { name: `${at}_${sample.replace(/ /g, "_")}_${tag}_1.00mA.csv`, text: `${lines.join("\n")}\n` };
}
