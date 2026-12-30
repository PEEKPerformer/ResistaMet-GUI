---
title: "Keithley 2400 error codes: -113, -420, 803 and VISA timeouts"
description: "What -113, -410, -420, -221, -222, -230, 803, 824 and 825 mean on a Keithley 2400, why 803 comes after a switch to 4-wire, and what to do after a VISA timeout."
---

# Keithley 2400 error codes and VISA timeouts

**A message of the app?** Look under [Troubleshooting](troubleshooting.md). This page is for your own scripts.

The instrument keeps its errors, oldest first. Ask with `:SYST:ERR?` until the answer is `0,"No error"`.

| Code | Keithley's words | Usual cause |
|---|---|---|
| **-113** | Undefined header | A command it does not know: a typing error, a space inside the command, or none before the number |
| **-410** | Query INTERRUPTED | The next command was sent before the last answer was read |
| **-420** | Query UNTERMINATED | You read, and there was no answer to give: no question was asked, or it was refused. **Look at the error before it**, often -113 |
| **-221** | Settings conflict | Allowed, but not with the present settings: often a level above a range that was picked by hand |
| **-222** | Parameter data out of range | More than the model can do, or a sweep step that does not fit the sweep. The old value stays |
| **-230** | Data corrupt or stale | Data was asked for that is not there, such as the statistics of an empty buffer |
| **803** | Not permitted with OUTPUT off | A reading was asked for with the output off. [Often after a switch to 4-wire](#803-after-a-switch-to-4-wire) |
| **824** | Cannot exceed compliance range | The measuring range is above the one that the limit is in; after a reset the limit is 105 µA. Set the limit first, then the range: `:SENS:CURR:PROT 1E-2`, `:SENS:CURR:RANG 1E-2`. The old range stays |
| **825** | Invalid with auto-ohms on | In auto ohms the instrument chooses the current, its range and the voltage limit itself. `:SENS:RES:MODE MAN` first |

One bad command in a line takes the rest of the line with it: after `:SENS:DATE?; :SENS:FUNC?` neither is answered.

## 803 after a switch to 4-wire { #803-after-a-switch-to-4-wire }

**Changing between 2-wire and 4-wire turns the output off.** So does changing the guard. Switch first, then turn it on:

```
:SYST:RSEN ON
:OUTP ON
:READ?
```

Connect the sense leads before `:OUTP ON`. With one off, [the voltage can go above the one you set](safety.md#4-wire-connect-the-sense-leads-first).

**The manual says 802.** In its Table B-1 the numbers from 800 to 809 are one too low: section 18 has their neighbors one higher, and our 2400 and 2420 both answer 803.

## Timeouts { #timeouts }

| PyVISA says | Number | It means |
|---|---|---|
| `VI_ERROR_TMO` | -1073807339 | No answer in time |
| `VI_ERROR_RSRC_NFOUND` | -1073807343 | Nothing at this address: power, cable, address, driver |
| `VI_ERROR_INV_OBJECT` | -1073807346 | The connection was closed before |

`VI_ERROR_TMO` has three usual causes:

- **The question was refused.** Ask `:SYST:ERR?`.
- **The reading takes longer than the timeout.** 10 NPLC, auto zero on and a filter of 10 take several seconds, a long sweep takes minutes. Raise `timeout`, in milliseconds.
- **The output is off** (803).

### After a timeout, clear before you ask again

The 2400 keeps the answer that nobody took. The next question then gets that answer, or none. `*CLS` does not help. A device clear does:

```python
instrument.clear()
```

It also ends a sweep. On our 2400 it changed no setting and **left the output on**. Send `:OUTP OFF`, and ask `:OUTP?`, before you touch the leads.

### 5 s takes 17 s { #why-5-s-takes-17-s }

An NI GPIB-USB-HS does not know seconds, only about a dozen fixed limits. NI's driver takes the next one up, and most run longer than their name. Measured on one adapter with NI-488.2 on Windows:

| You ask for | It takes |
|---|---|
| 100 ms | 0.13 s |
| 300 ms | 0.26 s |
| 1 s | 1.05 s |
| 2 s or 3 s | 4.2 s |
| 5 s or 10 s | **16.8 s** |
| 20 s or 30 s | 33.6 s |

A second adapter, on a Mac with [our driver](gpib-mac.md), took 20 s for 5 s. For a quick answer ask for 1 s.

**Does every command take 16.78 s, whatever timeout you set?** In nearly all our recordings NI's driver gives the step that addresses the instrument the limit called 10 s, so a wait of exactly this length suggests that something holds the bus there. We have not seen it ourselves. [One user of a 2401](https://stackoverflow.com/q/79868179) cured it by having the driver unaddress the instrument after each read and write: `instrument.set_visa_attribute(0x3FFF0184, 1)`. PyVISA calls this setting `enable_unaddressing`. The answer there takes it for the T1 delay, which is another one.

## Sources

*2400 Series SourceMeter User's Manual*, 2400S-900-01 Rev. K, p. 2-12 and appendix B. Timeouts and the late answer: our own measurements, [GPIB-USB-HS](design/ni_usb_gpib_protocol.md) and [a 2400](bench_state.md).
