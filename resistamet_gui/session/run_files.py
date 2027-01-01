"""Where a run's data files go and which exporter writes them.

Pure path and exporter construction: no instrument.
"""
import os
import re
import time
from datetime import datetime
from pathlib import Path

from ..data_export import FileReplaced, get_column_config, make_exporter
from ..formatting import fault_words
from ..simulator import is_practising
from .run_header import build_metadata


MODE_FILE_TAGS = {
    'resistance': 'R',
    'source_v': 'VSRC',
    'source_i': 'ISRC',
    'four_point': '4PP',
    'vdp': 'vdP',
}


#: Where practice runs go, beside the operators' folders. No operator's folder
#: can have the name: :func:`sanitize_path_component` strips the underscore.
PRACTICE_FOLDER = '_simulated'


def data_root(data_directory) -> Path:
    """The folder that holds the operators' folders, for the instrument in use.

    Practice has one of its own, so that nothing that reads an operator's
    runs -- the results, a map, today's samples -- can come upon a made-up one.
    """
    root = Path(str(data_directory))
    return root / PRACTICE_FOLDER if is_practising() else root


def sanitize_path_component(name: str) -> str:
    """Sanitize a string for safe use in file paths.

    Removes path traversal characters and special characters that could
    cause security issues or file system problems.
    """
    # Remove path traversal sequences
    sanitized = re.sub(r'\.\.+', '', name)
    sanitized = re.sub(r'[/\\]', '', sanitized)
    # Replace non-alphanumeric characters with underscores
    sanitized = ''.join(c if c.isalnum() or c in '-_' else '_' for c in sanitized)
    # Remove leading/trailing underscores and collapse multiple underscores
    sanitized = re.sub(r'_+', '_', sanitized).strip('_')
    return sanitized or 'unnamed'


#: What Windows keeps for devices, in any case. The superscript digits count.
_DEVICE_NAMES = re.compile(r'(con|prn|aux|nul|(com|lpt)[1-9\u00b9\u00b2\u00b3])', re.IGNORECASE)


def operator_folder(username: str) -> str:
    """The name of an operator's folder in the data folder. Windows makes none
    called ``Con`` or ``aux``: such a name gets an underscore, on every system,
    as a data folder may be shared between them."""
    name = sanitize_path_component(username)
    return f'{name}_' if _DEVICE_NAMES.fullmatch(name) else name


def create_base_path(data_directory, username, sample_name, mode, source_value_str,
                      timestamp=None) -> Path:
    """Base path for one run's data files, without an extension.

    Username and sample name are sanitized against path traversal and
    cross-platform filename rules; the exporter adds the extension(s).
    """
    base_dir = data_root(data_directory)
    base_dir.mkdir(parents=True, exist_ok=True)

    user_dir = base_dir / operator_folder(username)
    user_dir.mkdir(exist_ok=True)

    stamp = int(time.time()) if timestamp is None else int(timestamp)
    mode_tag = MODE_FILE_TAGS.get(mode, 'DATA')
    # Said in the name as well: a file gets copied out of its folder.
    practice = 'SIMULATED_' if is_practising() else ''
    base_name = (f"{stamp}_{sanitize_path_component(sample_name)}_{practice}{mode_tag}_"
                 f"{source_value_str}")
    return user_dir / base_name


def finalize_failure(exporter, error) -> str:
    """What to tell the operator when a run's file could not be completed."""
    path = exporter.output_paths[0]
    if not os.path.exists(path):
        return (f"The data file is no longer at {path}: the file, its folder or its drive "
                f"was moved, deleted or disconnected during the run. If it still exists, "
                f"it has the {exporter.row_count} rows.")
    if isinstance(error, FileReplaced):
        return (f"Another file took the place of {path} during the run, as a sync program can "
                f"do. It is not this run's: the rows written since then are lost.")
    lost = f" {exporter.refused_rows} more could not be written." if exporter.refused_rows else ''
    return (f"The data file could not be completed: {fault_words(error)}. {path} has the "
            f"{exporter.row_count} rows written before that, and no end block.{lost}")


def missing_rows(exporter) -> str:
    """What to tell the operator when a finished file lacks rows, with the count."""
    lost, path = exporter.refused_rows, exporter.output_paths[0]
    return (f"{lost} {'row' if lost == 1 else 'rows'} could not be written and "
            f"{'is' if lost == 1 else 'are'} missing from the data file. {path} has the "
            f"other {exporter.row_count}.")


def open_exporter(base_path, mode, settings, username, sample_name, instrument_idn, start_time,
                   aux_columns=None, aux_units=None, effective=None, spot=None, say=None,
                   said=None, last_calibrated=None, last_self_test=None):
    """Build the run's exporter. Returns (exporter, primary filename).

    ``effective``: settings the instrument reported back after configuration,
    recorded beside the requested ones (see ``build_metadata``).

    ``spot``: the header block of a four-point run that is one placement of a
    map; None for every other run.

    ``said``: the run's ``events.said``.

    ``last_calibrated``: the day stored in the instrument, None without one.
    ``last_self_test``: the day of the last one, how it went and on what.

    ``say``: the run's ``events.log``, for what the exporter has to tell the
    operator (see ``make_exporter``).
    """
    columns, units = get_column_config(mode, settings['measurement'],
                                       aux_columns=aux_columns, aux_units=aux_units)
    export_metadata = build_metadata(
        user=username,
        sample_name=sample_name,
        mode=mode,
        settings=settings,
        instrument_idn=instrument_idn,
        last_calibrated=last_calibrated,
        last_self_test=last_self_test,
        start_time=datetime.fromtimestamp(start_time),
        aux_columns=aux_columns,
        effective=effective,
        spot=spot,
        said=said,
    )

    exporter = make_exporter(
        base_path=base_path,
        metadata=export_metadata,
        columns=columns,
        units=units,
        output_settings=settings.get('output'),
        say=say,
    )
    try:
        primary_paths = exporter.output_paths
        filename = str(primary_paths[0]) if primary_paths else str(base_path)
    except Exception:
        # The caller gets no exporter back, so nobody else can close the
        # file that was just created.
        try:
            exporter.finalize()
        except Exception:
            pass
        raise
    return exporter, filename
