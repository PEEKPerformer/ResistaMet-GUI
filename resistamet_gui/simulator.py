"""Public entry point for the in-package Keithley 2400-family simulator.

The simulator is the same one tests use to validate SCPI fidelity against
captured hardware traces (see ``tests/fixtures/scpi_traces*``). Enabling it
at runtime lets reviewers, demo builds, and CI smoke tests exercise the GUI
end-to-end with no instrument attached.
"""
from __future__ import annotations

from typing import Optional

import pyvisa

from ._simulator import FakeResourceManager


_active = False
#: A person switched to the simulated instrument in a running program
#: (:func:`start_practice`), rather than ``--simulate`` having started it.
_practising = False
#: What ``pyvisa.ResourceManager`` was before the first enable, so it can be
#: put back. The app never needs this — it simulates for its whole life — but
#: a test process runs simulated and real code in turn, and a fake left bound
#: process-wide silently changes what later tests are measuring.
_original_resource_manager = None


def enable_simulation(
    *,
    dut_resistance_ohms: float = 100.0,
    dut_voltage_offset: float = 0.0,
    model: str = "2420",
    gpib_address: str = "GPIB0::24::INSTR",
    noise_rsd: float = 0.0,
    aux_address: str = "ASRL6::INSTR",
    sim_temp_c: float = 25.0,
    stream_address: str = "ASRL7::INSTR",
    lead_resistance_ohms: float = 0.0,
    idn: Optional[str] = None,
) -> None:
    """Replace ``pyvisa.ResourceManager`` with the in-package fake.

    Must be called *before* any code path constructs a ResourceManager —
    in practice, before ``QApplication`` runs and before the user picks an
    instrument in the connect dialog. After this returns, every subsequent
    ``pyvisa.ResourceManager()`` instantiation hands back a
    :class:`~resistamet_gui._simulator.FakeResourceManager` that vends a
    single ``model``-flavored fake instrument at ``gpib_address``.

    Idempotent — safe to call more than once; later calls override earlier
    DUT/model parameters. :func:`disable_simulation` undoes it.
    """
    global _active, _original_resource_manager

    if _original_resource_manager is None:
        _original_resource_manager = pyvisa.ResourceManager

    def _factory(*_args, **_kwargs):
        return FakeResourceManager(
            gpib_address=gpib_address,
            dut_resistance_ohms=dut_resistance_ohms,
            dut_voltage_offset=dut_voltage_offset,
            idn=idn,
            model=model if idn is None else None,
            noise_rsd=noise_rsd,
            aux_address=aux_address,
            sim_temp_c=sim_temp_c,
            stream_address=stream_address,
            lead_resistance_ohms=lead_resistance_ohms,
        )

    pyvisa.ResourceManager = _factory  # type: ignore[assignment]
    _active = True


def disable_simulation() -> None:
    """Put the real ``pyvisa.ResourceManager`` back. A no-op if never enabled."""
    global _active, _practising, _original_resource_manager

    if _original_resource_manager is not None:
        pyvisa.ResourceManager = _original_resource_manager  # type: ignore[assignment]
        _original_resource_manager = None
    _active = _practising = False


def is_simulating() -> bool:
    """Return True if :func:`enable_simulation` has been called this process."""
    return _active


#: What a practice instrument answers to ``*IDN?``: its serial number goes
#: into every file header, and into the name of its check log.
PRACTICE_IDN = "KEITHLEY INSTRUMENTS INC.,MODEL 2420,SIMULATED,C30   Mar 17 2006 09:29:29/A02  /SIM"


def start_practice(gpib_address: str, aux_driver: str, aux_address: str) -> None:
    """Put a simulated instrument where the real one is, for a person to try
    the program on: at the address in use, with a 100 ohm sample and a little
    noise. It lasts until :func:`stop_practice` or the end of the process, so
    no launch begins with it.
    """
    global _practising

    sensors = {'aux_address': aux_address} if aux_driver == 'arduino_thermocouple' \
        else {'stream_address': aux_address}
    enable_simulation(gpib_address=gpib_address, idn=PRACTICE_IDN, noise_rsd=1e-3, **sensors)
    _practising = True


def stop_practice() -> None:
    disable_simulation()


def is_practising() -> bool:
    return _practising
