"""An invalid van der Pauw result reaches every reader as invalid.

``test_vdp_validity`` covers the calculation, the run and the file. These are
the readers after them: the ``vdp_result`` and ``vdp_geometry_complete``
events, and the run summary the app and an agent are given. Before, the event
dropped ``valid`` and the reason, so a run with a reading in compliance was
shown as NON-HOMOGENEOUS with an asymmetry of 0 %.
"""
from resistamet_gui.constants import KEITHLEY_STAT_BIT_COMPLIANCE
from resistamet_gui.session import run_summary
from resistamet_gui.session.events import (VdpGeometryCompletePayload,
                                           VdpResultPayload)
from resistamet_gui.session.run_summary import summarise

from .test_vdp_validity import CLEAN, _footer, _run, _script_reads

#: Sense leads swapped at geometries 2 and 4.
SWAPPED = [0.1, -0.1, -0.3, 0.3, 0.1, -0.1, -0.3, 0.3]


def _compliance_run(tmp_path, monkeypatch, **measurement):
    reads = list(CLEAN)
    reads[2] = (0.1, KEITHLEY_STAT_BIT_COMPLIANCE)        # geometry 2, +I
    _script_reads(monkeypatch, reads)
    return _run(tmp_path, **measurement)


def _result(sink):
    return sink.of_type('vdp_result')[0].payload


def _file_lines(sink):
    with open(sink.of_type('run_ended')[0].payload['path'], encoding='utf-8') as handle:
        return handle.readlines()


# --------------------------------------------------------------------------
# The events
# --------------------------------------------------------------------------


class TestTheEventsCarryValidity:
    def test_a_clean_run(self, fake_rm, tmp_path, monkeypatch):
        _script_reads(monkeypatch, CLEAN)
        sink = _run(tmp_path)
        payload = _result(sink)
        assert payload['valid'] is True and payload['invalid_reason'] == ''
        assert payload['compliance'] is False and payload['compliance_readings'] == ''
        assert [e.payload['compliance'] for e in sink.of_type('vdp_geometry_complete')] == \
            [[], [], [], []]

    def test_a_reading_in_compliance(self, fake_rm, tmp_path, monkeypatch):
        sink = _compliance_run(tmp_path, monkeypatch)
        payload, footer = _result(sink), _footer(sink)
        assert payload['valid'] is False
        assert payload['invalid_reason'] == footer['vdp_result.invalid_reason']
        assert payload['compliance'] is True
        assert payload['compliance_readings'] == 'V_32,41'
        assert [e.payload['compliance'] for e in sink.of_type('vdp_geometry_complete')] == \
            [[], ['V_32,41'], [], []]

    def test_signs_that_are_not_one_samples(self, fake_rm, tmp_path, monkeypatch):
        _script_reads(monkeypatch, SWAPPED)
        payload = _result(_run(tmp_path))
        assert payload['valid'] is False and payload['compliance'] is False
        assert 'sign inconsistency' in payload['invalid_reason']

    def test_a_payload_from_before_the_fields_still_validates(self):
        old = dict(rho_a=1.0, rho_b=1.0, rho_avg=1.0, sheet_resistance=1.0, q_a=1.0,
                   q_b=1.0, f_a=1.0, f_b=1.0, homogeneous=True, asymmetry_pct=0.0,
                   current_a=1e-3, thickness_cm=0.05)
        result = VdpResultPayload(**old)
        assert (result.valid, result.invalid_reason, result.compliance,
                result.compliance_readings) == (True, '', False, '')
        geometry = VdpGeometryCompletePayload(
            index=0, name='G1', group='A', label_pos='V_21,34', v_pos=0.1,
            label_neg='V_12,34', v_neg=-0.1, current_a=1e-3)
        assert geometry.compliance == []


# --------------------------------------------------------------------------
# The run summary (MCP)
# --------------------------------------------------------------------------


class TestTheSummarySaysInvalid:
    def test_a_reading_in_compliance(self, fake_rm, tmp_path, monkeypatch):
        """Was headlined 'NOT homogeneous by ASTM F76 (asymmetry 0 % > 10 %)'."""
        sink = _compliance_run(tmp_path, monkeypatch)
        summary = summarise(_file_lines(sink))
        result = summary['result']
        assert result['valid'] is False
        assert 'at V_32,41 the voltage limit was reached' in result['invalid_reason']
        assert result['compliance_readings'] == ['V_32,41']
        assert result['headline'].startswith('INVALID result: ')
        assert result['invalid_reason'] in result['headline']
        assert 'homogeneous' not in result['headline']
        assert result['homogeneity']['homogeneous'] is None
        assert 'not assessed' in result['homogeneity']['note']
        # The numbers are still there, and the row is counted.
        assert result['R_s']['value'] > 0
        assert summary['compliance'] == {'rows': 1, 'kinds': {'V_COMP': 1}}

    def test_signs_that_are_not_one_samples(self, fake_rm, tmp_path, monkeypatch):
        """R_s is NaN in the file: that is an invalid result, not a missing one."""
        _script_reads(monkeypatch, SWAPPED)
        result = summarise(_file_lines(_run(tmp_path)))['result']
        assert result['valid'] is False
        assert 'sign inconsistency' in result['invalid_reason']
        assert result['headline'].startswith('INVALID result: ')
        assert result['R_s']['value'] is None
        assert 'no result' not in result.get('note', '')

    def test_a_clean_run(self, fake_rm, tmp_path, monkeypatch):
        _script_reads(monkeypatch, CLEAN)
        result = summarise(_file_lines(_run(tmp_path)))['result']
        assert result['valid'] is True and 'invalid_reason' not in result
        assert 'within the 10 % of ASTM F76' in result['headline']
        assert result['homogeneity']['homogeneous'] is True

    def test_a_file_from_before_validity_was_written_is_valid(self):
        result = summarise(["# mode: vdp\n", "a\n", "1\n", "# --- run completed ---\n",
                            "# vdp_result.sheet_resistance: 1.0\n",
                            "# vdp_result.homogeneous: false\n",
                            "# vdp_result.asymmetry_pct: 12.0\n",
                            "# vdp_result.thickness_cm: 0.0\n"])['result']
        assert result['valid'] is True
        assert 'over the 10 % of ASTM F76' in result['headline']

    def test_the_uncertainty_text_is_the_model_the_calculation_uses(self):
        text = run_summary.UNCERTAINTY_VDP
        assert 'reciprocal pairs' in text
        assert '(1/4) sqrt((R_1 - R_3)^2 + (R_2 - R_4)^2)' in text
        assert 'standard error of the four' not in text
        assert 'source accuracy of I' in run_summary.UNCERTAINTY_FOUR_POINT
