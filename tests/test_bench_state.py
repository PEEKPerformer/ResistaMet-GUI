"""The bench script, against the simulator: what it says, and what it never does."""
import importlib.util
import json
from pathlib import Path

import pytest
import pyvisa

from resistamet_gui._simulator import FakeKeithley
from resistamet_gui.session import current_finder

SCRIPT = Path(__file__).parents[1] / 'scripts' / 'bench_state.py'


@pytest.fixture
def bench(monkeypatch):
    spec = importlib.util.spec_from_file_location('bench_state', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(pyvisa, 'ResourceManager', pyvisa.ResourceManager)   # put back after
    monkeypatch.setattr('time.sleep', lambda seconds: None)
    monkeypatch.setattr(current_finder, 'FPP_AUTOSELECT_MIN_SETTLE_S', 0.0)
    return module


def _run(bench, tmp_path, *arguments):
    code = bench.main(['--simulate', '2400', '--out', str(tmp_path), *arguments])
    items = json.loads((tmp_path / 'report.json').read_text())['items']
    return code, {item['item']: item for item in items}


def test_every_part_passes_on_a_healthy_instrument(bench, tmp_path):
    code, items = _run(bench, tmp_path)
    assert [name for name, item in items.items() if not item['pass']] == []
    assert code == 0 and len(items) > 40


def test_the_output_is_never_on_with_more_than_a_volt_or_a_milliamp(bench, tmp_path,
                                                                   monkeypatch):
    """Looked at in the instrument, at every reading of every part."""
    seen = []
    compute = FakeKeithley._compute_read

    def watched(self):
        state = self.state
        volts = [state['sens_volt_prot']] if state['sour_func'] == 'CURR' else self._levels()
        amps = self._levels() if state['sour_func'] == 'CURR' else [state['sens_curr_prot']]
        seen.append((max(map(abs, volts)), max(map(abs, amps)),
                     state['syst_rsen'] and state['sour_func'] == 'VOLT'))
        return compute(self)
    monkeypatch.setattr(FakeKeithley, '_compute_read', watched)
    _run(bench, tmp_path)
    assert len(seen) > 40
    assert max(volts for volts, _amps, _open in seen) <= 1.0
    assert max(amps for _volts, amps, _open in seen) <= 1e-3
    assert not any(depends_on_sense for _volts, _amps, depends_on_sense in seen)


@pytest.mark.parametrize('writes, why', [
    ([':SOUR:FUNC VOLT', ':SOUR:VOLT 2', ':SENS:CURR:PROT 0.001'], '2 V'),
    ([':SOUR:FUNC CURR', ':SOUR:CURR 0.002', ':SENS:VOLT:PROT 1'], '0.002 A'),
    ([':SOUR:FUNC CURR', ':SOUR:CURR 0.0001', ':SENS:VOLT:PROT 5'], '5 V'),
    ([':SYST:RSEN ON', ':SOUR:VOLT 0.1', ':SENS:CURR:PROT 0.001'], 'sense leads'),
    ([":SENS:FUNC 'RES'"], 'auto ohms'),
])
def test_it_refuses_to_switch_on_more(bench, fake_rm, writes, why):
    keithley = bench.Bench('GPIB0::24::INSTR').connect()
    for command in ['*RST', ':SENS:FUNC:CONC OFF', *writes]:
        keithley.write(command)
    with pytest.raises(bench.TooMuch, match=why):
        keithley.write(':OUTP ON')
    assert fake_rm.opened[-1].state['outp'] is False


def test_without_the_sense_leads_nothing_is_measured(bench, tmp_path, monkeypatch):
    real = FakeKeithley._compute_one_point

    def sense_open(self, level):
        volts, amps, ohms, reached = real(self, level)
        return (0.0 if self.state['syst_rsen'] else volts), amps, ohms, reached
    monkeypatch.setattr(FakeKeithley, '_compute_one_point', sense_open)
    code, items = _run(bench, tmp_path, '--only', 'words')
    assert code == 1 and len(items) == 1
    assert 'check the sense leads' in next(iter(items.values()))['detail']


def test_a_word_that_does_not_mean_what_the_manual_says_fails(bench, tmp_path, monkeypatch):
    """An instrument that never sets bit 22."""
    real = FakeKeithley._status_word
    monkeypatch.setattr(FakeKeithley, '_status_word',
                        lambda self, reached: real(self, reached) & ~(1 << 22))
    code, items = _run(bench, tmp_path, '--only', 'words')
    assert code == 1
    assert items['resistance_4wire_manual: the word says what was set']['detail'] == \
        'sense 2-wire, not 4-wire'
    assert items['source_i_2wire: the word says what was set']['pass']


def test_its_traces_are_ones_the_other_tests_can_read(bench, tmp_path):
    """The point of taking them: they go to tests/fixtures as they are."""
    from .fakes.trace_format import Trace
    from .test_status_word import read_trace
    _run(bench, tmp_path, '--only', 'words')
    paths = sorted((tmp_path / 'traces').glob('*.json'))
    assert len(paths) == len(bench.WORDS) + 2       # and the two limits
    for path in paths:
        assert Trace.read(path).events
        [(name, asked, words)] = read_trace(path)
        assert name == path.stem and words
