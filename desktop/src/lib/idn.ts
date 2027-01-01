// The parts of an *IDN? reply a person asks for: "KEITHLEY INSTRUMENTS
// INC.,MODEL 2420,1230523,C30   Mar 17 2006 09:29:29/A02  /H/L". The manual
// (2400 series, 10-2) gives it as manufacturer, model, serial, firmware.

interface Identity {
  serial: string | null;
  firmware: string | null;
}

export function identityOf(idn: string): Identity {
  const [, , serial = "", ...firmware] = idn.split(",");
  return {
    serial: serial.trim() || null,
    firmware: firmware.join(",").trim().replace(/\s+/g, " ") || null,
  };
}

/** "2009-01-21", the day stored in the instrument, in words. Midnight here: a
    date alone is read as midnight in Greenwich, which is the day before in America. */
export const calibratedOn = (day: string): string =>
  new Date(`${day}T00:00`).toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" });
