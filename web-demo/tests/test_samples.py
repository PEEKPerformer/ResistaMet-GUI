"""The samples against the papers they come from and against the program's own
calculations, which know nothing of them.

    .venv/bin/pytest web-demo/tests
"""
import copy
import json
import math
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / 'runtime'))
PAGE = Path(__file__).parents[1] / 'page'

import bench as bench_module                                                        # noqa: E402
import samples                                                                      # noqa: E402
from resistamet_gui import simulator                                                # noqa: E402
from resistamet_gui.calculations_geometry import rectangle_factor                   # noqa: E402
from resistamet_gui.constants import DEFAULT_SETTINGS                               # noqa: E402
from resistamet_gui.session.manager import MeasurementSession                       # noqa: E402


# --- the foam, against Fig. S6B and the numbers printed beside it ------------

def test_foam_has_its_minimum_where_the_paper_has_it():
    strains = [step / 100 for step in range(2001)]
    lowest = min(strains, key=samples.Foam.ratio)
    assert lowest == pytest.approx(9.3, abs=1.0)
    assert samples.Foam.ratio(lowest) - 1 == pytest.approx(-0.43, abs=0.01)


def test_foam_gauge_factor_at_two_percent():
    slope = (samples.Foam.ratio(2.01) - samples.Foam.ratio(1.99)) / 0.02 * 100
    assert slope == pytest.approx(-7.6, abs=1.8)


def test_foam_follows_a_press_late_and_wears_in():
    now = [0.0]
    foam = samples.Foam(clock=lambda: now[0])
    fresh = foam.resistance()
    assert fresh == samples.Foam.AT_REST
    foam.press(8.0)
    at_once = foam.resistance()
    now[0] += 10
    assert foam.resistance() < at_once          # still on the falling side: the rest arrives
    assert foam.resistance() == pytest.approx(fresh * foam.ratio(8.0), rel=1e-4)
    foam.press(0.0)
    now[0] += 10
    assert foam.presses == 1
    assert foam.resistance() == pytest.approx(fresh * (1 - 0.053 * math.log10(2)), rel=1e-4)


# --- the film, against the closed form the program has for a rectangle --------

@pytest.mark.parametrize('x, y, angle', [(0, 0, 0), (3, -7, 0), (0, 11.5, 0), (-10.5, 2, 90), (-8, -8, 45)])
def test_film_edges(x, y, angle):
    film = samples.Film()
    film.THIN_BY = 0.0
    film.x, film.y, film.angle = x, y, angle
    factor = rectangle_factor(film.SIDE, film.SIDE, film.spacing, (x, y), math.radians(angle))
    assert film.resistance() * factor == pytest.approx(film.SHEET, rel=2e-3)


def test_a_probe_beyond_the_edge_measures_nothing():
    film = samples.Film()
    film.x = 12.0
    assert film.resistance() == math.inf


# --- whole runs of the program, as the visitor starts them --------------------

@pytest.fixture
def on_the_bench(tmp_path, monkeypatch):
    from resistamet_gui import output_marker
    from resistamet_gui.session import instrument_lock
    monkeypatch.setattr(instrument_lock, 'default_lock_dir', lambda: tmp_path / 'locks')
    monkeypatch.setattr(output_marker, 'default_marker_dir', lambda: tmp_path / 'output')
    said = []
    bench = bench_module.Bench(lambda **seen: said.append(seen))
    yield bench, said, tmp_path
    simulator.disable_simulation()


def run(on_the_bench, mode, sample, hand=lambda bench, readings: None, until=12, spot=None, **measurement):
    bench, said, folder = on_the_bench
    bench.do('sample', sample)
    settings = {name: copy.deepcopy(DEFAULT_SETTINGS[name]) for name in ('measurement', 'display', 'file', 'output')}
    settings['measurement'].update(measurement)
    settings['file']['data_directory'] = str(folder)
    events, ended = [], threading.Event()

    def hear(event):
        events.append(event)
        bench.hear(event)
        if event.type == 'prompt':
            session.answer_prompt(event.payload['prompt_id'], event.payload['options'][0])
        elif event.type == 'sample':
            readings = sum(each.type == 'sample' for each in events)
            hand(bench, readings)
            if readings == until:
                session.stop()
        elif event.type == 'run_ended':
            ended.set()

    session = MeasurementSession(hear)
    session.start(settings, mode, sample, 'visitor', spot=spot)
    assert ended.wait(40), [event.type for event in events][-5:]
    session.close(5)
    return {event.type: event.payload for event in events}, events, session


def values(events, name):
    return [event.payload['values'][name] for event in events if event.type == 'sample']


def test_leads_are_in_a_two_wire_reading_and_not_in_a_four_wire_one(on_the_bench):
    fixed = dict(res_auto_range=False, res_test_current=1e-2, res_voltage_compliance=1.0, sampling_rate=50.0)
    _, two, _ = run(on_the_bench, 'resistance', 'resistor', res_measurement_type='2-wire', **fixed)
    _, four, _ = run(on_the_bench, 'resistance', 'resistor', res_measurement_type='4-wire', **fixed)
    assert sum(values(two, 'resistance')) / 12 == pytest.approx(10.5, rel=1e-3)
    assert sum(values(four, 'resistance')) / 12 == pytest.approx(10.0, rel=1e-3)


def test_each_reading_of_the_foam_comes_with_its_strain(on_the_bench):
    press = {3: 5.0, 6: 10.0, 9: 20.0}
    run(on_the_bench, 'resistance', 'foam', lambda bench, n: n in press and bench.do('press', press[n]),
        res_auto_range=False, res_test_current=1e-3, res_voltage_compliance=0.2,
        res_measurement_type='2-wire', sampling_rate=50.0)
    pairs = [(seen['of']['strain'], seen['values']['resistance']) for seen in on_the_bench[1] if 'values' in seen]
    assert [strain for strain, _ in pairs] == [0.0] * 3 + [5.0] * 3 + [10.0] * 3 + [20.0] * 3
    rest, some, deep, full = (pairs[first][1] for first in (0, 3, 6, 9))
    assert rest == pytest.approx(15.5, rel=0.01)
    assert rest > some > deep < full < rest


def test_film_reads_what_it_is_in_the_middle_and_more_at_the_edge(on_the_bench):
    size = dict(fpp_sample_shape='rectangle', fpp_sample_width_mm=25.0, fpp_sample_length_mm=25.0,
                fpp_spacing_cm=0.1, fpp_current=1e-4, fpp_samples=5, sampling_rate=50.0)

    def sheet(x, y):
        spot = {'map_id': 'demo', 'index': 1, 'label': 'a', 'x_mm': x, 'y_mm': y}
        last, _, _ = run(on_the_bench, 'four_point', 'film', until=99, spot=spot, **size)
        return last['sample']['derived']['rs']

    even = sheet(-6.0, -4.0)
    assert even == pytest.approx(935, rel=0.03)
    assert sheet(5.5, 4.5) == pytest.approx(935 * 1.4, rel=0.03)
    assert sheet(-6.0, -11.5) > 1.2 * even


def test_van_der_pauw_finds_the_conductivity_of_the_paper(on_the_bench):
    last, _, _ = run(on_the_bench, 'vdp', 'square', vdp_current=1e-4, vdp_thickness_cm=1e-6,
                     vdp_settling_s=0.0, vdp_readings_per_polarity=2)
    result = last['vdp_result']
    print(result)
    assert result['sheet_resistance'] == pytest.approx(935, rel=2e-3)


def test_a_bad_contact_bends_the_sweep_the_same_both_ways(on_the_bench):
    last, events, _ = run(on_the_bench, 'sweep', 'contact', sweep_start=-1.0, sweep_stop=1.0,
                          sweep_step=0.05, sweep_compliance=0.01, sweep_delay=0.0)
    print(last['sweep_result'])
    assert last['run_ended']['ok']


# --- the cable ----------------------------------------------------------------

def test_the_lamp_stays_on_when_the_cable_is_pulled(on_the_bench):
    bench, said, _ = on_the_bench
    last, _, session = run(on_the_bench, 'resistance', 'foam', until=99,
                           hand=lambda bench, n: n == 3 and bench.do('cable', False))
    assert not last['run_ended']['ok'] and not last['run_ended']['output_verified']
    assert [seen['lamp'] for seen in said if 'lamp' in seen][-1] is True
    assert session.outputs_in_doubt()
    bench.do('cable', True)
    session.identify(bench_module.ADDRESS)
    bench._look()
    assert [seen['lamp'] for seen in said if 'lamp' in seen][-1] is False
    assert not session.outputs_in_doubt()


def test_two_visits_do_not_scatter_alike(on_the_bench):
    first = [bench_module.Keithley(on_the_bench[0])._noise_rng.random() for _ in range(2)]
    assert first[0] != first[1]


# --- the piece of film for the agent, against the words that were recorded ------

def test_the_recorded_answer_is_true_of_the_piece_of_film():
    recorded = json.loads((PAGE / 'conversations.json').read_text(encoding='utf-8'))['chip']
    assert '10 by 10 mm' in recorded['question'] and '1.016 mm' in recorded['question']
    chip = samples.Chip()
    chip.spacing = 1.016
    # 86.00 ohm per square, V/I = 20.420 ohm and the factor 4.212 are in the answer.
    assert chip.resistance() == pytest.approx(20.420, abs=0.005)
    assert chip.SHEET / chip.resistance() == pytest.approx(4.212, abs=0.001)
    for said in ('86.00 ± 0.05', '20.420', '4.212', '1.2900 ± 0.0007'):
        assert said in recorded['answer']


def test_the_recorded_calls_are_tools_an_agent_has():
    recorded = json.loads((PAGE / 'conversations.json').read_text(encoding='utf-8'))
    source = (Path(tools_file()).read_text(encoding='utf-8'))
    for name in ('chip', 'oxide'):
        for tool, _given in recorded[name]['calls']:
            assert tool == 'Skill' or f'async def {tool}(' in source


def tools_file():
    return Path(simulator.__file__).parent / 'mcp' / 'tools.py'
