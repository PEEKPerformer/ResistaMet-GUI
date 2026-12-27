"""A result file as text, whichever way it was written.

A run is one CSV; compression and HDF5 are how it is stored. Read back, all
three are the same lines -- ``#`` header, column row, data rows, ``#`` end
block -- so a client parses one format and needs to know nothing about the
others.
"""
import gzip
import zlib
from pathlib import Path
from typing import Iterator

from ..data_export import _CSV_END_MARKER, _csv_line, _metadata_line

#: What a run writes when it ends (``ContinuousRun`` and ``VdpRun``). HDF5
#: keeps all of a file's attributes in one unordered set, header and end
#: alike; these tell the end block from the header.
_END_KEYS = ('ended_at', 'total_samples', 'duration_s', 'end_reason', 'marks_unwritten',
             'rows_unwritten')
_END_BLOCKS = ('instrument_state.', 'spot_stats.', 'statistics.', 'sweep_result.', 'vdp_result.',
               'test_state.', 'test_result.')

_CHUNK = 1 << 20
_ROWS = 4096


class Unreadable(Exception):
    """The file cannot be read back; the message says why."""


class TooLarge(Exception):
    """The file's text is longer than the caller will take."""


def read_text(path: Path, limit: int) -> str:
    """The text of a ``.csv``, ``.csv.gz`` or ``.h5`` result, at most
    ``limit`` characters of it: a small archive can hold a very long run."""
    out, length = [], 0
    for piece in _pieces(path):
        length += len(piece)
        if length > limit:
            raise TooLarge()
        out.append(piece)
    return ''.join(out)


def read_lines(path: Path) -> Iterator[str]:
    """The same text a line at a time, each with its line break; as long a file
    as there is, in the memory of a short one. A damaged file raises
    ``Unreadable`` where the damage is reached."""
    rest = ''
    for piece in _pieces(path):
        *whole, rest = (rest + piece).split('\n')
        for line in whole:
            yield line + '\n'
    if rest:
        yield rest


def _pieces(path: Path) -> Iterator[str]:
    if path.name.endswith('.csv.gz'):
        return _gzip_pieces(path)
    if path.name.endswith('.h5'):
        return _hdf5_pieces(path)
    return _plain_pieces(path)


def _plain_pieces(path: Path) -> Iterator[str]:
    with open(path, 'r', encoding='utf-8', errors='replace') as handle:
        yield from iter(lambda: handle.read(_CHUNK), '')


def _gzip_pieces(path: Path) -> Iterator[str]:
    try:
        with gzip.open(path, 'rt', encoding='utf-8', errors='replace') as handle:
            yield from iter(lambda: handle.read(_CHUNK), '')
    except (gzip.BadGzipFile, EOFError, zlib.error) as e:
        raise Unreadable(f"{path.name} is damaged or cut off: {e}") from e


def _hdf5_pieces(path: Path) -> Iterator[str]:
    """What ``Hdf5Exporter`` wrote, as ``CsvExporter`` would have."""
    try:
        import h5py
    except ImportError as e:
        raise Unreadable("HDF5 files need the h5py package, which is not installed here") from e
    try:
        file = h5py.File(path, 'r')
    except OSError as e:
        # Also a run still going: HDF5 will not share a file being written.
        raise Unreadable(f"{path.name} cannot be opened. It is still being written, "
                         f"or its run was cut off: {e}") from e
    with file:
        attributes = {key: _plain(value) for key, value in file.attrs.items()}
        columns = attributes.pop('columns', None)
        if columns is None or 'data' not in file:
            raise Unreadable(f"{path.name} is not a ResistaMet file")
        end = {key: value for key, value in attributes.items()
               if key in _END_KEYS or key.startswith(_END_BLOCKS)}
        units = attributes.pop('units', None)
        if units is not None:
            attributes['units'] = ','.join(units)
        yield ''.join(_metadata_line(key, value) for key, value in attributes.items() if key not in end)
        yield _rows([columns])
        data = file['data']
        for start in range(0, len(data), _ROWS):
            yield _rows([cell.decode('utf-8', 'replace') if isinstance(cell, bytes) else cell for cell in row]
                        for row in data[start:start + _ROWS].tolist())
        if end:
            yield f"{_CSV_END_MARKER}\n" + ''.join(_metadata_line(key, value) for key, value in end.items())


def _rows(rows) -> str:
    return ''.join(map(_csv_line, rows))


def _plain(value):
    """An attribute as the Python value it was: h5py answers in numpy's."""
    return value.tolist() if hasattr(value, 'tolist') else value
