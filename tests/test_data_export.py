"""
Unit tests for the DualExporter class.

Tests cover:
- Dual export initialization
- Row writing
- Finalization with metadata
- Column configuration
"""

import json
import os
import pytest
from pathlib import Path

from resistamet_gui.data_export import (
    DualExporter,
    get_column_config,
)
from resistamet_gui.session.run_header import build_metadata


@pytest.fixture
def temp_export_dir(tmp_path):
    """Create a temporary directory for exports."""
    return tmp_path


@pytest.fixture
def basic_metadata():
    """Basic metadata for testing."""
    return {
        'user': 'test_user',
        'sample': 'test_sample',
        'mode': 'resistance',
    }


class TestDualExporterInit:
    """Tests for DualExporter initialization."""

    def test_creates_csv_file(self, temp_export_dir, basic_metadata):
        """Test that CSV file is created on init."""
        base_path = temp_export_dir / "test_measurement"
        exporter = DualExporter(
            base_path=base_path,
            metadata=basic_metadata,
            columns=['elapsed_s', 'R_ohm'],
        )

        assert exporter.csv_path.exists()
        exporter.finalize()

    def test_csv_has_headers(self, temp_export_dir, basic_metadata):
        """Test that CSV file has column headers."""
        base_path = temp_export_dir / "test_measurement"
        exporter = DualExporter(
            base_path=base_path,
            metadata=basic_metadata,
            columns=['elapsed_s', 'R_ohm'],
        )
        exporter.finalize()

        with open(exporter.csv_path) as f:
            header = f.readline().strip()
            assert header == 'elapsed_s,R_ohm'


class TestRowWriting:
    """Tests for writing data rows."""

    def test_write_row_to_csv(self, temp_export_dir, basic_metadata):
        """Test that rows are written to CSV."""
        base_path = temp_export_dir / "test_measurement"
        exporter = DualExporter(
            base_path=base_path,
            metadata=basic_metadata,
            columns=['elapsed_s', 'R_ohm'],
        )

        exporter.write_row([1.0, 100.5])
        exporter.write_row([2.0, 101.3])
        exporter.finalize()

        with open(exporter.csv_path) as f:
            lines = f.readlines()
            assert len(lines) == 3  # Header + 2 data rows
            assert [line.strip() for line in lines[1:]] == ['1,100.5', '2,101.3']

    def test_row_count_tracking(self, temp_export_dir, basic_metadata):
        """Test that row count is tracked correctly."""
        base_path = temp_export_dir / "test_measurement"
        exporter = DualExporter(
            base_path=base_path,
            metadata=basic_metadata,
            columns=['elapsed_s', 'R_ohm'],
        )

        assert exporter.row_count == 0
        exporter.write_row([1.0, 100.5])
        assert exporter.row_count == 1
        exporter.write_row([2.0, 101.3])
        assert exporter.row_count == 2
        exporter.finalize()


class TestFinalization:
    """Tests for export finalization."""

    def test_creates_json_on_finalize(self, temp_export_dir, basic_metadata):
        """Test that JSON file is created on finalize."""
        base_path = temp_export_dir / "test_measurement"
        exporter = DualExporter(
            base_path=base_path,
            metadata=basic_metadata,
            columns=['elapsed_s', 'R_ohm'],
            units=['s', 'Ohm'],
        )

        exporter.write_row([1.0, 100.5])
        exporter.finalize()

        assert exporter.json_path.exists()

    def test_json_contains_metadata(self, temp_export_dir, basic_metadata):
        """Test that JSON file contains metadata."""
        base_path = temp_export_dir / "test_measurement"
        exporter = DualExporter(
            base_path=base_path,
            metadata=basic_metadata,
            columns=['elapsed_s', 'R_ohm'],
        )

        exporter.write_row([1.0, 100.5])
        exporter.finalize()

        with open(exporter.json_path) as f:
            data = json.load(f)

        assert 'meta' in data
        assert data['meta']['user'] == 'test_user'
        assert data['meta']['sample'] == 'test_sample'

    def test_json_contains_data(self, temp_export_dir, basic_metadata):
        """Test that JSON file contains data array."""
        base_path = temp_export_dir / "test_measurement"
        exporter = DualExporter(
            base_path=base_path,
            metadata=basic_metadata,
            columns=['elapsed_s', 'R_ohm'],
        )

        exporter.write_row([1.0, 100.5])
        exporter.write_row([2.0, 101.3])
        exporter.finalize()

        with open(exporter.json_path) as f:
            data = json.load(f)

        assert 'data' in data
        assert len(data['data']) == 2
        assert data['data'][0] == [1.0, 100.5]
        assert data['row_count'] == 2

    def test_end_metadata_merged(self, temp_export_dir, basic_metadata):
        """Test that end metadata is merged on finalize."""
        base_path = temp_export_dir / "test_measurement"
        exporter = DualExporter(
            base_path=base_path,
            metadata=basic_metadata,
            columns=['elapsed_s', 'R_ohm'],
        )

        exporter.write_row([1.0, 100.5])
        exporter.finalize(end_metadata={'ended_at': '2025-01-01T12:00:00'})

        with open(exporter.json_path) as f:
            data = json.load(f)

        assert data['meta']['ended_at'] == '2025-01-01T12:00:00'


class TestContextManager:
    """Tests for context manager support."""

    def test_context_manager_finalizes(self, temp_export_dir, basic_metadata):
        """Test that context manager finalizes on exit."""
        base_path = temp_export_dir / "test_measurement"

        with DualExporter(
            base_path=base_path,
            metadata=basic_metadata,
            columns=['elapsed_s', 'R_ohm'],
        ) as exporter:
            exporter.write_row([1.0, 100.5])

        # JSON should exist after context exit
        assert (base_path.with_suffix('.json')).exists()


class TestColumnConfig:
    """Tests for column configuration helper."""

    def test_resistance_mode_columns(self):
        """Test column config for resistance mode."""
        columns, units = get_column_config('resistance')
        assert 'elapsed_s' in columns
        assert 'R_ohm' in columns

    def test_four_point_mode_columns(self):
        """Test column config for four_point mode."""
        columns, units = get_column_config('four_point')
        assert 'elapsed_s' in columns
        assert 'Rs_ohm_sq' in columns
        assert 'rho_ohm_cm' in columns
        assert 'sigma_S_cm' in columns

    def test_unknown_mode_fallback(self):
        """Test fallback for unknown mode."""
        columns, units = get_column_config('unknown_mode')
        assert (columns, units) == (['elapsed_s', 'value'], ['s', ''])


class TestCheckpointing:
    """Tests for checkpoint/recovery functionality."""

    def test_flush_creates_checkpoint(self, temp_export_dir, basic_metadata):
        """Test that flush() creates a checkpoint file."""
        base_path = temp_export_dir / "test_measurement"
        exporter = DualExporter(
            base_path=base_path,
            metadata=basic_metadata,
            columns=['elapsed_s', 'R_ohm'],
        )

        exporter.write_row([1.0, 100.5])
        exporter.flush(checkpoint=True)

        checkpoint_path = base_path.with_suffix('.json.tmp')
        assert checkpoint_path.exists()

        # Clean up
        exporter.finalize()

    def test_checkpoint_contains_data(self, temp_export_dir, basic_metadata):
        """Test that checkpoint file contains all data."""
        base_path = temp_export_dir / "test_measurement"
        exporter = DualExporter(
            base_path=base_path,
            metadata=basic_metadata,
            columns=['elapsed_s', 'R_ohm'],
        )

        exporter.write_row([1.0, 100.5])
        exporter.write_row([2.0, 101.3])
        exporter.flush(checkpoint=True)

        checkpoint_path = base_path.with_suffix('.json.tmp')
        with open(checkpoint_path) as f:
            data = json.load(f)

        assert data['row_count'] == 2
        assert len(data['data']) == 2
        assert data['meta']['_checkpoint'] is True

        exporter.finalize()

    def test_finalize_removes_checkpoint(self, temp_export_dir, basic_metadata):
        """Test that finalize() removes the checkpoint file."""
        base_path = temp_export_dir / "test_measurement"
        exporter = DualExporter(
            base_path=base_path,
            metadata=basic_metadata,
            columns=['elapsed_s', 'R_ohm'],
        )

        exporter.write_row([1.0, 100.5])
        exporter.flush(checkpoint=True)

        checkpoint_path = base_path.with_suffix('.json.tmp')
        assert checkpoint_path.exists()

        exporter.finalize()
        assert not checkpoint_path.exists()

    def test_recover_from_checkpoint(self, temp_export_dir, basic_metadata):
        """Test recovery from checkpoint file."""
        base_path = temp_export_dir / "test_measurement"
        exporter = DualExporter(
            base_path=base_path,
            metadata=basic_metadata,
            columns=['elapsed_s', 'R_ohm'],
        )

        exporter.write_row([1.0, 100.5])
        exporter.write_row([2.0, 101.3])
        exporter.flush(checkpoint=True)

        # Simulate crash - don't finalize, just close
        checkpoint_path = base_path.with_suffix('.json.tmp')

        # Recover
        recovered = DualExporter.recover_from_checkpoint(checkpoint_path)

        assert recovered is not None
        assert recovered['row_count'] == 2
        assert recovered['meta']['_recovered'] is True
        assert '_checkpoint' not in recovered['meta']

    def test_find_checkpoints(self, temp_export_dir, basic_metadata):
        """Test finding checkpoint files in directory."""
        # Create two measurements with checkpoints
        for name in ['measurement1', 'measurement2']:
            base_path = temp_export_dir / name
            exporter = DualExporter(
                base_path=base_path,
                metadata=basic_metadata,
                columns=['elapsed_s', 'R_ohm'],
            )
            exporter.write_row([1.0, 100.0])
            exporter.flush(checkpoint=True)

        checkpoints = DualExporter.find_checkpoints(temp_export_dir)
        assert len(checkpoints) == 2


class TestBuildMetadata:
    """Tests for metadata building helper."""

    def test_basic_metadata_fields(self):
        """Test that basic metadata fields are present."""
        meta = build_metadata(
            user='test_user',
            sample_name='test_sample',
            mode='resistance',
            settings={'measurement': {}},
        )

        assert meta['user'] == 'test_user'
        assert meta['sample'] == 'test_sample'
        assert meta['mode'] == 'resistance'
        assert 'started_at' in meta
        assert 'software_version' in meta

    def test_mode_specific_params(self):
        """Test that mode-specific params are included."""
        settings = {
            'measurement': {
                'res_test_current': 0.001,
                'res_voltage_compliance': 21.0,
            }
        }
        meta = build_metadata(
            user='test_user',
            sample_name='test_sample',
            mode='resistance',
            settings=settings,
        )

        assert meta['params']['test_current_A'] == 0.001
        assert meta['params']['voltage_compliance_V'] == 21.0

    def test_resistance_metadata_records_enhanced_mode(self):
        """The offset_compensated_ohms field tells downstream readers
        whether σ_R came from the Enhanced R-spec column or V/I
        propagation. Materially affects how the σ should be interpreted.
        """
        # Enhanced ON.
        meta_on = build_metadata(
            user='u', sample_name='s', mode='resistance',
            settings={'measurement': {'res_offset_comp': True}},
        )
        assert meta_on['params']['offset_compensated_ohms'] is True

        # Enhanced OFF.
        meta_off = build_metadata(
            user='u', sample_name='s', mode='resistance',
            settings={'measurement': {'res_offset_comp': False}},
        )
        assert meta_off['params']['offset_compensated_ohms'] is False

        # Missing (older config): defaults to False so old CSVs aren't
        # silently re-interpreted as Enhanced.
        meta_missing = build_metadata(
            user='u', sample_name='s', mode='resistance',
            settings={'measurement': {}},
        )
        assert meta_missing['params']['offset_compensated_ohms'] is False
        # Re-assert the value test_mode_specific_params used to check
        # before this fence post — it sat as a dangling reference to a
        # variable in the previous test method's scope.
        meta_with_current = build_metadata(
            user='u', sample_name='s', mode='resistance',
            settings={'measurement': {'res_test_current': 0.001}},
        )
        assert meta_with_current['params']['test_current_A'] == 0.001
