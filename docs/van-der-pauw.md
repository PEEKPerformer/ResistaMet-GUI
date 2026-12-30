---
title: "van der Pauw with a Keithley 2400: wiring and result"
description: "Sheet resistance of a flat film of any outline by ASTM F76 with a Keithley 2400: four contacts, the four wirings, and what the 10 % means."
---

# van der Pauw with a Keithley 2400

For a flat film of any outline, without holes, with four contacts on its edge. You connect four leads and move them three times; the app says where to.

[![The first wiring: a square film with its contacts 1 to 4, and which lead goes to which](screenshots/van_der_pauw_wiring.png)](screenshots/van_der_pauw_wiring.png)

1. **Make four small contacts** on the edge, on a square in the corners, and number them 1 to 4 counter-clockwise. The film must lie on a substrate that does not conduct.
2. Open **van der Pauw** and name the **Sample**. **Thickness** is needed for the resistivity only, with its unit: `150 nm`.
3. **Current**: 1 mA until you change it, with a **Voltage limit** of 5 V. [The table for the four-point probe](four-point.md#choose-the-current) holds here too: on a square the voltage is about current × Rs / 4.5, and has to stay below the limit. The current goes both ways. Before the first film on an instrument, [check it with a resistor](four-point.md#check-the-instrument).
4. **Start**. The output is off. Connect the four leads as the drawing shows. Force HI and LO are INPUT/OUTPUT, Sense HI and LO are 4-WIRE SENSE.
5. **Measure**, or Enter. The app sends the current both ways and turns the output off again.
6. Three more times: **move every lead one corner counter-clockwise**, then **Measure**.

Take as long as you like between the wirings. [Touch the leads](safety.md) only while the lamp says **Off**. If the instrument does not confirm that, the measurement ends: then do not touch the leads, and look at its OUTPUT light. Leave the OUTPUT button alone between the wirings: the app does not look again until you press **Measure**.

**Cables on this bench**, under **More**, gives each lead in the drawing the color of your cable.

## The four wirings { #the-four-wirings }

Contacts 1 to 4 counter-clockwise. The app shows each one when it is due; the table is for wiring by hand. **Turn the output off before you move a lead.**

| Wiring | INPUT/OUTPUT HI | INPUT/OUTPUT LO | 4-WIRE SENSE HI | 4-WIRE SENSE LO |
|---|---|---|---|---|
| 1 | 2 | 1 | 3 | 4 |
| 2 | 3 | 2 | 4 | 1 |
| 3 | 4 | 3 | 1 | 2 |
| 4 | 1 | 4 | 2 | 3 |

With the current both ways these are the eight readings of ASTM F76.

## What you get

The sheet resistance with its [±](uncertainty.md), the resistivity if you gave a thickness, and how far the two groups of wirings are apart. ASTM F76 allows 10 %.

**Two groups that agree do not show that the film is uniform.** They check the contacts, the wiring, and that nothing drifted.

With version 2 this has run on a resistor and in the simulator, [not yet on a real film](tested.md).

## If a reading cannot be right

The app says why and asks for that wiring again:

| It says | Look at |
|---|---|
| The voltage limit was reached | A contact that is open, or too much current for this film |
| A resistance of zero or below | Two leads that are swapped |
| Another resistance each way of the current | A bad contact. [What else it can be](troubleshooting.md#the-two-directions-of-the-current-disagree) |
| More than 10 % from the wiring with current and voltage exchanged | A contact, or a lead at the wrong corner |

**Measure again**, or **Keep it and go on**. **Retake** measures an earlier wiring again. The first reading stays in the file.

If the readings cannot be those of one sample, there is **No result**, with the reason.
