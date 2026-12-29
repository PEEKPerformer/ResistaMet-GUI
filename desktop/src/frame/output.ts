// The instrument's output as the frame shows it: in the lamp, and in the edge
// of the display. It says what the instrument last reported, never what a
// setting asks for.

export type Output =
  | {
      state: "off";
      /** When the instrument confirmed it, "14:31:52". Null: a run has had it
       *  on and told it to go off, and the instrument has not confirmed that.
       *  Any other output that is not confirmed off is unknown. */
      readBack: string | null;
    }
  | {
      state: "on";
      /** The voltage at the terminals, "102.4 mV"; null before the first
       *  reading. */
      volts: string | null;
      /** "5 V", or "1 mA" where voltage is sourced; null when the instrument
       *  sets its own. */
      limit: string | null;
      /** Paused, or on its way off. Either way the output is on. */
      phase?: "paused" | "stopping" | undefined;
      /** Stopping, but a reading that nothing cuts short is under way:
       *  "in about 56 s". */
      offWhen?: string | undefined;
      /** The touch threshold, "30 V", when the output is above it. */
      above?: string | undefined;
    }
  | {
      /** Nothing here has reached the instrument yet, and nothing says that an
       *  output was left on: an ordinary morning. */
      state: "unconnected";
      /** On the way there now. */
      connecting: boolean;
      /** Its address, "GPIB0::24::INSTR". */
      where: string;
    }
  | {
      /** Another ResistaMet process has the instrument, and what was read back
       *  here before says nothing of it any more. */
      state: "elsewhere";
      /** It has turned the output on. */
      on: boolean;
    }
  | {
      /** There is a reason for doubt. */
      state: "unknown";
      /** "was on 0:14 ago", "not confirmed off". */
      detail: string;
      /** It was on when contact was lost, so it may still be. */
      mayBeOn: boolean;
    };

/** The look the lamp and the display's edge share. */
export type Edge = "off" | "on" | "hazard" | "lost" | "unknown" | "unconnected";

export function edgeOf(output: Output): Edge {
  switch (output.state) {
    case "off":
      return output.readBack === null ? "unknown" : "off";
    case "unconnected":
      return output.state;
    case "on":
      return output.above === undefined ? "on" : "hazard";
    case "elsewhere":
      return output.on ? "on" : "unknown";
    case "unknown":
      return output.mayBeOn ? "lost" : "unknown";
  }
}

/** The output as the drawings of the instrument take it: without contact, or
 *  before it has said that it is off, there is nothing they could show of it. */
export function drawnOutput(output: Output): "on" | "off" | "unknown" {
  if (output.state === "off") return output.readBack === null ? "unknown" : "off";
  return output.state === "on" ? "on" : "unknown";
}

/** The same for the circuits, which draw what may be live in the alarm color and
 *  not what nobody has asked the instrument yet. */
export function circuitOutput(output: Output): "on" | "off" | "unread" | "unknown" {
  switch (output.state) {
    case "off":
      return output.readBack === null ? "unknown" : "off";
    case "on":
      return "on";
    case "unconnected":
      return "unread";
    case "elsewhere":
      return output.on ? "unknown" : "unread";
    case "unknown":
      return output.mayBeOn ? "unknown" : "unread";
  }
}

/** The lamp's words. The big one is the output's own state, so a paused run
 *  still reads "On" from across the room. */
export function lampWords(output: Output): { word: string; volts: string | null; small: string } {
  switch (output.state) {
    case "off":
      if (output.readBack === null) return { word: "Asked off", volts: null, small: "Output, not read back" };
      return { word: "Off", volts: null, small: `Output, read back ${output.readBack}` };
    case "on": {
      const { volts, limit, phase, offWhen, above } = output;
      const small = [phase === "paused" ? "Paused, output on" : offWhen ? `Output, off ${offWhen}` : "Output", limit && `limit ${limit}`, above && `above ${above}`];
      return {
        word: phase === "stopping" && !offWhen ? "Turning off" : "On",
        volts: phase === "stopping" ? null : volts,
        small: small.filter(Boolean).join(", "),
      };
    }
    case "unconnected":
      return { word: output.connecting ? "Connecting" : "Not connected", volts: null, small: output.where };
    case "elsewhere":
      return output.on ? { word: "On", volts: null, small: "Output, by another ResistaMet" } : { word: "In use", volts: null, small: "By another ResistaMet" };
    case "unknown":
      return { word: "Unknown", volts: null, small: `Output, ${output.detail}` };
  }
}

/** Said beside a question, where somebody decides whether to touch the leads. */
export function besideQuestion(output: Output): string {
  if (output.state === "off") return output.readBack === null ? "The output was told to go off, and has not confirmed it." : "Output is off.";
  if (output.state === "elsewhere") return output.on ? "Another ResistaMet has the output on." : "Another ResistaMet is using the instrument. Whether the output is off is not known.";
  if (output.state === "unconnected" || (output.state === "unknown" && !output.mayBeOn)) return "Whether the output is off is not known.";
  return "An output may still be on: check the front panel.";
}
