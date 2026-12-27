"""What a run records about its spot: position effect, warning, header block."""
import copy
import math

import pytest

from resistamet_gui import calculations_geometry as geo
from resistamet_gui.constants import DEFAULT_SETTINGS
from resistamet_gui.schema.spots import SampleGeometry
from resistamet_gui.session.spot_record import (
    applied_correction,
    check_spot_position, rows_lateral_factor, spot_record_from_settings,
)

#: A 20 s x 20 s square with s = 1 mm, the example of the design document.
SQUARE = SampleGeometry(shape='rectangle', width_mm=20.0, length_mm=20.0)
WAFER = SampleGeometry(shape='circle', diameter_mm=50.8)


def _settings(spot=None, **measurement):
    settings = {'measurement': copy.deepcopy(DEFAULT_SETTINGS['measurement'])}
    settings['measurement'].update(measurement)
    if spot is not None:
        settings['spot'] = spot
    return settings


def _spot(**fields):
    return {'map_id': 'wafer7', 'index': 1, 'label': 'A', **fields}


class TestCheckSpotPosition:
    def test_unbounded_sample_has_nothing_to_check(self):
        assert check_spot_position(SampleGeometry(), 1.0, 5.0, 5.0, 0.0) is None

    def test_centre_costs_nothing(self):
        position = check_spot_position(SQUARE, 1.0, 0.0, 0.0, 0.0)
        assert position.relative_error == pytest.approx(0.0, abs=1e-12)
        assert position.factor_here == pytest.approx(position.factor_centre)
        assert position.edge_clearance_s == pytest.approx(8.5)

    def test_array_parallel_to_an_edge_three_spacings_away(self):
        """The design's table: about 5 % at 3 s, from the geometry module."""
        position = check_spot_position(SQUARE, 1.0, 0.0, 7.0, 0.0)
        assert position.edge_clearance_s == pytest.approx(3.0)
        assert position.factor_here == pytest.approx(
            geo.rectangle_factor(20.0, 20.0, 1.0, (0.0, 7.0), 0.0))
        assert position.relative_error == pytest.approx(0.0532, abs=5e-4)

    def test_angle_is_in_degrees(self):
        along_y = check_spot_position(SQUARE, 1.0, 7.0, 0.0, 90.0)
        along_x = check_spot_position(SQUARE, 1.0, 0.0, 7.0, 0.0)
        assert along_y.relative_error == pytest.approx(along_x.relative_error)

    def test_circle(self):
        position = check_spot_position(WAFER, 1.016, 15.0, 0.0, 90.0)
        assert position.factor_centre == pytest.approx(geo.circle_factor(50.8, 1.016))
        assert position.edge_clearance_s == pytest.approx(
            (25.4 - math.hypot(15.0, 1.5 * 1.016)) / 1.016)
        assert position.relative_error > 0

    @pytest.mark.parametrize("x_mm", [9.0, 8.5, 20.0])
    def test_a_tip_on_or_past_the_edge_is_off_the_sample(self, x_mm):
        position = check_spot_position(SQUARE, 1.0, x_mm, 0.0, 0.0)
        assert position.off_sample
        assert position.edge_clearance_s <= 0
        assert position.factor_here is None and position.relative_error is None

    def test_off_a_circle(self):
        assert check_spot_position(WAFER, 1.016, 25.0, 0.0, 0.0).off_sample


class TestSpotRecord:
    def test_no_spot_no_record(self):
        assert spot_record_from_settings(_settings()) is None

    def test_a_label_only_spot_on_an_unbounded_sample(self):
        record = spot_record_from_settings(_settings(_spot()))
        assert record.position is None
        assert not record.off_sample and not record.near_edge
        assert record.header() == {
            'map_id': 'wafer7', 'index': 1, 'label': 'A',
            'x_mm': None, 'y_mm': None, 'angle_deg': 0.0,
            'sample': {'shape': 'unbounded', 'diameter_mm': None,
                       'width_mm': None, 'length_mm': None},
            'position_correction': 'warn', 'edge_warn_pct': 1.0,
        }

    def test_a_position_on_an_unbounded_sample_is_recorded_without_a_factor(self):
        record = spot_record_from_settings(_settings(_spot(x_mm=3.0, y_mm=4.0)))
        assert record.position is None
        assert record.header()['x_mm'] == 3.0
        assert 'factor_here' not in record.header()

    def test_the_header_carries_the_position_effect(self):
        record = spot_record_from_settings(_settings(
            _spot(x_mm=0.0, y_mm=7.0), fpp_spacing_cm=0.1,
            fpp_sample_shape='rectangle', fpp_sample_width_mm=20.0,
            fpp_sample_length_mm=20.0))
        header = record.header()
        assert header['sample'] == {'shape': 'rectangle', 'diameter_mm': None,
                                    'width_mm': 20.0, 'length_mm': 20.0}
        assert header['edge_clearance_s'] == pytest.approx(3.0)
        assert header['relative_error'] == pytest.approx(
            header['factor_centre'] / header['factor_here'] - 1.0)
        assert record.near_edge and not record.off_sample

    def test_the_threshold_decides_the_warning(self):
        def record(warn_pct):
            return spot_record_from_settings(_settings(
                _spot(x_mm=0.0, y_mm=7.0), fpp_spacing_cm=0.1, fpp_edge_warn_pct=warn_pct,
                fpp_sample_shape='rectangle', fpp_sample_width_mm=20.0,
                fpp_sample_length_mm=20.0))
        # The rows assume an unbounded sheet (4.532) and the factor here is
        # 4.225: the file's Rs is 7.3 % off, which is what the threshold meets.
        assert record(7.0).near_edge
        assert not record(8.0).near_edge

    def test_legacy_keys_give_the_outline(self):
        record = spot_record_from_settings(_settings(
            _spot(x_mm=0.0, y_mm=0.0), fpp_geometry='circle', fpp_diameter_cm=5.08))
        assert record.geometry.shape == 'circle'
        assert record.geometry.diameter_mm == pytest.approx(50.8)
        assert record.position.factor_centre == pytest.approx(
            geo.circle_factor(50.8, 1.016))

    def test_the_spots_angle_wins_over_the_setting(self):
        settings = _settings(_spot(angle_deg=30.0), fpp_array_angle_deg=90.0)
        assert spot_record_from_settings(settings).angle_deg == 30.0
        settings = _settings(_spot(), fpp_array_angle_deg=90.0)
        assert spot_record_from_settings(settings).angle_deg == 90.0

    def test_off_sample(self):
        record = spot_record_from_settings(_settings(
            _spot(x_mm=30.0, y_mm=0.0), fpp_geometry='circle', fpp_diameter_cm=5.08))
        assert record.off_sample
        assert not record.near_edge
        assert record.header()['factor_here'] is None
        assert record.header()['edge_clearance_s'] < 0

    def test_an_undescribable_outline_or_spot_raises(self):
        with pytest.raises(ValueError):
            spot_record_from_settings(_settings(_spot(), fpp_sample_shape='circle'))
        with pytest.raises(ValueError):
            spot_record_from_settings(_settings(_spot(map_id='../x')))


class TestPositionCorrectionIsAlwaysWarn:
    """Nothing but 'warn' is implemented, so nothing else may be recorded."""

    def test_warn_is_recorded_without_comment(self):
        record = spot_record_from_settings(_settings(_spot()))
        assert record.position_correction == 'warn'
        assert record.ignored_position_correction is None

    @pytest.mark.parametrize("value", ['apply', 'APPLY', 'anything'])
    def test_anything_else_is_recorded_as_warn_and_remembered(self, value):
        record = spot_record_from_settings(_settings(_spot(), fpp_position_correction=value))
        assert record.position_correction == 'warn'
        assert record.header()['position_correction'] == 'warn'
        assert record.ignored_position_correction == value

    def test_missing_or_empty_means_warn(self):
        record = spot_record_from_settings(_settings(_spot(), fpp_position_correction=None))
        assert record.ignored_position_correction is None


class TestProbeSpacing:
    @pytest.mark.parametrize("spacing", [0.0, None])
    def test_a_missing_spacing_is_the_one_the_rows_assume(self, spacing):
        """build_row falls back to 0.1016 cm; the spot check must not refuse
        a run the rows would have computed."""
        settings = _settings(_spot(x_mm=0.0, y_mm=0.0), fpp_spacing_cm=spacing,
                             fpp_geometry='circle', fpp_diameter_cm=5.08)
        record = spot_record_from_settings(settings)
        assert record.position.factor_centre == pytest.approx(geo.circle_factor(50.8, 1.016))


def _measurement(**values):
    return _settings(**values)['measurement']


class TestRowsLateralFactor:
    """The factor the rows apply, asked of build_row itself."""

    def test_no_diameter_is_k_times_alpha(self):
        assert rows_lateral_factor(_measurement()) == pytest.approx(4.532)
        assert rows_lateral_factor(_measurement(fpp_k_factor=4.4, fpp_alpha=0.9)) == (
            pytest.approx(4.4 * 0.9))

    def test_a_diameter_is_the_f84_table(self):
        """S/D = 0.1016 / 5.08 = 0.02, where Table 3 prints 4.517."""
        factor = rows_lateral_factor(_measurement(
            fpp_geometry='circle', fpp_diameter_cm=5.08, fpp_thickness_um=100.0))
        assert factor == pytest.approx(4.517)

    def test_the_thickness_term_is_divided_out(self):
        """w/S = 1: F(w/S) is about 0.92 and belongs to the thickness, not to
        where on the sample the probe is."""
        thin = rows_lateral_factor(_measurement(
            fpp_geometry='circle', fpp_diameter_cm=5.08, fpp_thickness_um=100.0))
        thick = rows_lateral_factor(_measurement(
            fpp_geometry='circle', fpp_diameter_cm=5.08, fpp_thickness_um=1016.0))
        assert thick == pytest.approx(thin)

    def test_the_temperature_correction_is_not_in_rs(self):
        factor = rows_lateral_factor(_measurement(
            fpp_geometry='circle', fpp_diameter_cm=5.08, fpp_thickness_um=100.0,
            fpp_temperature_c=30.0, fpp_dopant_type='n'))
        assert factor == pytest.approx(4.517)

    def test_a_sheet_resistance_needs_no_thickness(self):
        """Rs = F2 x V/I with none entered: Table 3 again, at S/D = 0.02."""
        assert rows_lateral_factor(_measurement(
            fpp_geometry='circle', fpp_diameter_cm=5.08, fpp_thickness_um=0.0)) == (
                pytest.approx(4.517))

    def test_rows_without_an_rs_have_no_factor(self):
        """The probe, three spacings long, does not fit on a 2 mm disc."""
        assert rows_lateral_factor(_measurement(
            fpp_geometry='circle', fpp_diameter_cm=0.2, fpp_thickness_um=0.0)) is None

    def test_it_is_what_a_row_of_the_run_would_hold(self):
        from resistamet_gui.session.samples import build_row
        measurement = _measurement(fpp_geometry='square', fpp_diameter_cm=2.0,
                                   fpp_thickness_um=50.0)
        row, derived = build_row('four_point', 1.0, {'voltage': 0.0123, 'current': 1e-4},
                                 'OK', '', measurement, 1.0, False, '2420', None)
        assert rows_lateral_factor(measurement) == pytest.approx(derived['rs'] / derived['ratio'])


class TestAppliedCorrection:
    """What the screen says a run will do with V and I, held to its rows."""

    def test_the_default_is_k_and_says_so(self):
        applied = applied_correction(_measurement(fpp_alpha=0.9, fpp_thickness_um=0.5))
        assert (applied.method, applied.f84_inputs) == ('legacy', [])
        assert (applied.k_factor, applied.alpha) == (4.532, 0.9)
        assert applied.factor == pytest.approx(4.532 * 0.9)
        assert applied.rho_from == 'thickness'

    @pytest.mark.parametrize('entered, because', [
        ({'fpp_diameter_cm': 5.0}, ['size']),
        ({'fpp_diameter_cm': 5.0, 'fpp_geometry': 'square'}, ['size', 'shape']),
        ({'fpp_temperature_c': 25.0, 'fpp_dopant_type': 'p'}, ['temperature']),
    ])
    def test_f84_names_the_input_that_chose_it(self, entered, because):
        applied = applied_correction(_measurement(fpp_thickness_um=100.0, **entered))
        assert (applied.method, applied.f84_inputs) == ('f84', because)
        assert applied.k_factor is None

    def test_a_temperature_without_a_dopant_corrects_nothing(self):
        applied = applied_correction(_measurement(fpp_diameter_cm=5.0, fpp_temperature_c=25.0))
        assert applied.f84_inputs == ['size']
        assert applied.temperature_c is None

    def test_the_f84_factor_is_with_its_thickness_term(self):
        """S/D = 0.02 and w/S = 1: 4.517 (Table 3) x 0.921 (Table 4)."""
        applied = applied_correction(_measurement(
            fpp_diameter_cm=5.08, fpp_thickness_um=1016.0))
        assert applied.thickness_ratio == pytest.approx(1.0)
        assert applied.thickness_term == pytest.approx(0.921, abs=1e-3)
        assert applied.factor == pytest.approx(4.517 * 0.921, rel=1e-3)
        assert applied.thickness_error is None

    @pytest.mark.parametrize('ratio, term', [(0.5, 0.9974), (1.0, 0.9214), (2.0, 0.6336)])
    def test_a_thick_sample_on_k_reads_high(self, ratio, term):
        """By 1/F(w/s) - 1, with F from Smits 1958, Table III: 8.5 % at 1."""
        applied = applied_correction(_measurement(fpp_thickness_um=1016.0 * ratio))
        assert applied.method == 'legacy' and applied.thickness_term is None
        assert applied.thickness_error == pytest.approx(1.0 / term - 1.0, abs=5e-4)

    def test_below_0_4_there_is_no_error_to_speak_of(self):
        assert applied_correction(_measurement(fpp_thickness_um=400.0)).thickness_error is None

    def test_a_bulk_model_uses_no_thickness(self):
        applied = applied_correction(_measurement(
            fpp_model='semi_infinite', fpp_thickness_um=5000.0))
        assert (applied.rho_from, applied.thickness_error) == ('bulk', None)

    def test_no_thickness_no_rho(self):
        assert applied_correction(_measurement(fpp_thickness_um=0.0)).rho_from == 'none'


class TestErrorAgainstTheRows:
    def test_same_sample_both_ways_the_two_errors_agree(self):
        """A 20 s square through the legacy keys: the Smits table and the
        closed form give the same centred factor to the table's digits."""
        record = spot_record_from_settings(_settings(
            _spot(x_mm=0.0, y_mm=7.0), fpp_spacing_cm=0.1, fpp_thickness_um=50.0,
            fpp_geometry='square', fpp_diameter_cm=2.0))
        assert record.factor_rows == pytest.approx(record.position.factor_centre, rel=1e-3)
        assert record.relative_error_rows == pytest.approx(record.position.relative_error,
                                                           abs=1e-3)
        assert record.warning_compares_with == 'rows'
        header = record.header()
        assert header['factor_rows'] == record.factor_rows
        assert header['relative_error_rows'] == pytest.approx(
            header['factor_rows'] / header['factor_here'] - 1.0)

    def test_an_outline_the_rows_do_not_share_shows_the_real_error(self):
        """Outline: 20 s square. Rows: unbounded sheet. The centred-outline
        error understates what is in the file."""
        record = spot_record_from_settings(_settings(
            _spot(x_mm=0.0, y_mm=7.0), fpp_spacing_cm=0.1,
            fpp_sample_shape='rectangle', fpp_sample_width_mm=20.0,
            fpp_sample_length_mm=20.0))
        assert record.factor_rows == pytest.approx(4.532)
        assert record.position.relative_error == pytest.approx(0.0532, abs=5e-4)
        assert record.relative_error_rows == pytest.approx(4.532 / 4.22513 - 1.0, abs=5e-4)
        assert record.warning_error == record.relative_error_rows

    def test_even_the_centre_warns_when_the_rows_assume_a_larger_sample(self):
        record = spot_record_from_settings(_settings(
            _spot(x_mm=0.0, y_mm=0.0), fpp_spacing_cm=0.1,
            fpp_sample_shape='rectangle', fpp_sample_width_mm=20.0,
            fpp_sample_length_mm=20.0))
        assert record.position.relative_error == pytest.approx(0.0, abs=1e-12)
        assert record.relative_error_rows == pytest.approx(4.532 / 4.44978 - 1.0, abs=1e-4)
        assert record.near_edge                       # 1.8 % > 1 %

    def test_without_a_rows_factor_the_outline_centre_is_the_comparison(self):
        record = spot_record_from_settings(_settings(
            _spot(x_mm=20.0, y_mm=0.0, angle_deg=90.0),
            fpp_sample_shape='circle', fpp_sample_diameter_mm=50.8,
            fpp_geometry='circle', fpp_diameter_cm=0.2))
        assert record.factor_rows is None and record.relative_error_rows is None
        assert record.warning_compares_with == 'centre'
        assert record.warning_error == record.position.relative_error
        assert record.header()['relative_error_rows'] is None

    def test_the_edge_is_judged_without_a_thickness_too(self):
        """Near the rim of a 50.8 mm disc, sheet resistance only: the warning
        used to be lost with the factor."""
        near_the_rim = dict(fpp_geometry='circle', fpp_diameter_cm=5.08)
        spot = _spot(x_mm=20.0, y_mm=0.0, angle_deg=90.0)
        without = spot_record_from_settings(_settings(spot, fpp_thickness_um=0.0, **near_the_rim))
        thin = spot_record_from_settings(_settings(spot, fpp_thickness_um=1.0, **near_the_rim))
        assert without.warning_compares_with == 'rows'
        assert without.relative_error_rows == pytest.approx(thin.relative_error_rows)

    def test_no_position_no_rows_factor(self):
        record = spot_record_from_settings(_settings(_spot()))
        assert record.factor_rows is None
        assert 'factor_rows' not in record.header()
