// What the bench says. The two sentences that are there before it is, are in index.html.

export const SAMPLES = {
  foam: {
    name: "graphene foam",
    view: "resistance",
    settings: { res_auto_range: false, res_test_current: 1e-3, res_voltage_compliance: 0.2, res_measurement_type: "2-wire", res_offset_comp: false },
    start: "Push the lever down. The app is measuring.",
    about: "The curve is a fit to Fig. S6B of our foam preprint. The resistance at rest is chosen.",
    link: ["the preprint", "https://doi.org/10.26434/chemrxiv-2026-vsz4h"],
  },
  resistor: {
    name: "10 Ω resistor",
    view: "resistance",
    settings: { res_auto_range: false, res_test_current: 1e-2, res_voltage_compliance: 1, res_measurement_type: "2-wire", res_offset_comp: true },
    start: "Press Start in the app, and Stop after a few readings. It will read more than 10 Ω.",
    after: ["The leads were in that reading. Choose “4-wire” in the app and start again.", "The two thin wires measure at the part itself, so the leads are out of it."],
    about: "The two leads are half an ohm together.",
  },
  film: {
    name: "conducting film",
    view: "four_point",
    settings: { fpp_sample_shape: "rectangle", fpp_sample_width_mm: 25, fpp_sample_length_mm: 25, fpp_spacing_cm: 0.1, fpp_current: 1e-4, fpp_samples: 10, fpp_thickness_um: 0.01, fpp_geometry: "square", fpp_diameter_cm: 2.5, fpp_edge_warn_pct: 5 },
    start: "Choose “5 points” in the app and press Start for each. Somewhere the film is thinner.",
    after: ["The number on the film is the app's result. Go on to the next place.", "Go on. You can also click any other place on the film.", "Go on. You can also click any other place on the film.", "Go on. You can also click any other place on the film.",
      "Try a place at the very edge. It reads high there though the film is no thinner: the current has less room. The app warns of it."],
    about: "935 Ω per square is our PEDOT-graphene film. The thin place is made up.",
    link: ["the paper", "https://doi.org/10.1016/j.synthmet.2025.117866"],
  },
  square: {
    name: "film, four contacts",
    view: "vdp",
    settings: { vdp_current: 1e-4, vdp_thickness_cm: 1e-6, vdp_readings_per_polarity: 5 },
    start: "Press Start in the app. It asks for four wirings, and the clips here move to each one.",
    after: "That is the conductivity in the paper. The simulated film was given that value, so this only checks the calculation.",
    about: "The same film, 10 nm thick, 1070 S/cm.",
    link: ["the paper", "https://doi.org/10.1016/j.synthmet.2025.117866"],
  },
  contact: {
    name: "bad contact",
    view: "sweep",
    settings: { sweep_start: -1, sweep_stop: 1, sweep_step: 0.05, sweep_compliance: 0.01 },
    start: "Press Start in the app. With good contacts it draws a straight line.",
    after: "The line bends. The app still gives a resistance, and warns that one number does not describe this sample.",
    about: "A made-up barrier in front of 500 Ω.",
  },
  chip: {
    name: "ITO film",
    shelf: false,
    view: "four_point",
    operator: "sam",
    start: "This is ITO on glass. Drag the probe down onto the film.",
    about: "The agent's text is a recording (Claude Sonnet 5.6). What the app does here is live.",
    link: ["Set it up", "https://bfer.land/ResistaMet-GUI/mcp/"],
  },
  oxide: {
    name: "oxide capacitor",
    view: "source_v",
    operator: "sam",
    shelf: false,
    about: "The agent's text is a recording (Claude Sonnet 5.6). What the app does here is live.",
    link: ["Set it up", "https://bfer.land/ResistaMet-GUI/mcp/"],
  },
};

/** Around a conversation. `readings`: how many the run has of which the answer speaks;
 *  `first`: how many paragraphs of the answer are shown before the visitor asks for the rest;
 *  `fit`: the answer, with the name of the file that was written. */
export const AGENT = {
  chip: {
    write: "Now type your question. Any keys will do.",
    whole: "Press Enter.",
    sent: "The agent is working. You can stop its run in the app.",
    after: "The agent entered the size you gave. Without it, the result would be 8 % too high.",
    broken: "The run was stopped, so there is no result.",
    again: "Ask again",
    readings: 20,
    first: 3,
    fit: (answer, said) => answer.replace(/`measurement_data\/[^`]+`/, `\`${said.wait_for.answer.status.path}\``),
    next: [["Try 60 V from home", "oxide"]],
  },
  oxide: {
    write: "Now you are at home and the capacitor is in the lab. Type your question.",
    whole: "Press Enter.",
    sent: "Watch the lamp on the instrument.",
    after: "The lamp stayed off. An agent may use 30 V at most, until a person raises that limit in the app.",
    broken: "The program did not answer.",
    again: "Ask again",
    readings: 0,
    first: 2,
    fit: (answer) => answer,
    next: [["Use an agent with your Keithley", { href: "https://bfer.land/ResistaMet-GUI/mcp/" }]],
  },
};

const volts = (value) => `${value} V`;
/** What the agent does with a tool, and what it hears: from the answer it got here. */
export const STEPS = {
  Skill: { asks: "Reads its instructions", hears: () => ({ text: "" }) },
  get_status: { asks: "Checks the status", hears: ({ state }) => ({ text: state }) },
  list_users: { asks: "Looks for your profile", hears: ({ users }) => ({ text: users.includes("sam") ? "sam" : "none" }) },
  get_profile: { asks: "Reads your settings", hears: () => ({ text: "" }) },
  identify_instrument: { asks: "Identifies the instrument", hears: ({ model }) => ({ text: `Keithley ${model}` }) },
  describe_mode: { asks: "Looks up what can be set", hears: () => ({ text: "" }) },
  list_tests: { asks: "Looks for a ready-made test", hears: () => ({ text: "none fits" }) },
  check_settings: {
    asks: "Checks its settings",
    hears: ({ can_start, agent_limits }) => can_start ? { text: "allowed" } : { text: `refused, ${volts(agent_limits.violations[0].allowed)} at most`, no: true },
  },
  start_run: { asks: "Starts the run", hears: () => ({ text: "" }) },
  wait_for: { asks: "Waits", hears: () => ({ text: "" }) },
  get_run_summary: { asks: "Reads the result", hears: ({ result }) => ({ text: `${result.Rs.mean.toFixed(2)} ± ${result.Rs.u_total.toFixed(2)} Ω/□` }) },
};

export const LINES = {
  loading: "This is my foam: silicone, with graphene lining its pores, so it conducts. Try the lever while the program loads.",
  failed: "The program did not start in this browser.",
  falling: "The pores close, more graphene touches, and the resistance falls.",
  rising: "Harder, and it goes back up. The real foam does that too. We think its junctions begin to slip apart.",
  pull: "Each mark is one reading. Now pull the cable out.",
  pulled: "The lamp is still on, but the program can no longer see that. The app warns you.",
  back: "Plugged in again. Press “Turn it off” in the app and watch the lamp.",
  confirmed: "The instrument says that its output is off.",
  stopped: "The run is in a file, with its settings and a checksum. “Open folder” downloads it.",
  key: "You pressed OUTPUT on the instrument. The program does not know that yet.",
  busy: "The run is being stopped first.",
};

/** What the program and the instrument say to each other, in plain words. */
export const SPOKEN = [
  [/^\*IDN\?/, "Who are you?"],
  [/^\*RST/, "Forget all settings."],
  [/^\*CLS/, "Clear your errors."],
  [/^:SYST:ERR\?/, "Did you refuse anything?"],
  [/^:OUTP(:STAT)? ON|^:OUTP(:STAT)? 1/, "Output on."],
  [/^:OUTP(:STAT)? OFF|^:OUTP(:STAT)? 0/, "Output off."],
  [/^:OUTP(:STAT)?\?/, "Is your output on?"],
  [/^:READ\?/, "Measure."],
  [/^:SYST:RSEN ON|^:SYST:RSEN 1/, "Use four wires."],
  [/^:SYST:RSEN OFF|^:SYST:RSEN 0/, "Use two wires."],
  [/^:SENS:VOLT:PROT\?/, "What is your voltage limit?"],
  [/^:SENS:CURR:PROT\?/, "What is your current limit?"],
  [/^:SENS:VOLT:PROT/, "Never more volts than this."],
  [/^:SENS:CURR:PROT/, "Never more current than this."],
  [/^:SOUR:FUNC/, "Source this."],
  [/^:SOUR:(CURR|VOLT)(:LEV)?(:IMM)?(:AMPL)? /, "This much."],
  [/NPLC/, "Take this long for a reading."],
  [/AVER/, "Averaging."],
  [/^:FORM/, "Answer with these."],
  [/^:ROUT:TERM/, "Which terminals?"],
  [/\?$/, "What is this set to?"],
];
export const spoken = (command) =>
  SPOKEN.find(([pattern]) => pattern.test(command) && (!command.endsWith("?") || pattern.source.includes("?$") || pattern.source.endsWith("\\?")))?.[1] ?? "";
