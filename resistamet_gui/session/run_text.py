"""A result file as text, whichever way it was written.

A run is one CSV; compression, HDF5 and the legacy pair of a CSV and a JSON are
how it is stored. Read back, all four are the same lines -- ``#`` header, column
row, data rows, ``#`` end block -- so a client parses one format and needs to
know nothing about the others.

``read_ends`` leaves the rows out: what a run was and what it came out at are
in the two blocks, and a listing of thousands of runs reads only those.
"""
import gzip
import io
import zlib
from contextlib import contextmanager
from itertools import dropwhile
from pathlib import Path
from typing import Any, BinaryIO, Iterable, Iterator, List, Mapping, Optional, Tuple, Union

from ..data_export import (_CSV_END_MARKER, _csv_line, _metadata_line, as_written,
                           legacy_metadata)

#: Why the numbers of a run do not count, in short (:func:`doubt`).
SETTINGS_MOVED = "the settings had moved"
DIRECTIONS_DISAGREE = "the two directions of the current disagree"


def in_doubt(end: Mapping[str, Any]) -> str:
    """Why the numbers of a run do not count, by its end block; '' when they do.

    ``end`` is nested, as the run has it, or flat, as its file has it. No
    status bit shows a level, so the rows themselves look like any other.
    """
    def said(block: str, key: str) -> Any:
        return end.get(f'{block}.{key}') or (end.get(block) or {}).get(key)

    since = said('read_back', 'in_doubt')
    return (f"{SETTINGS_MOVED}; in doubt are {since}" if since
            else said('spot_stats', 'invalid_reason') or '')


def doubt(end: Mapping[str, Any]) -> str:
    """The same in the few words of a list."""
    why = in_doubt(end)
    return next((short for short in (SETTINGS_MOVED, DIRECTIONS_DISAGREE)
                 if why.startswith(short)), why)


#: What a run wrote when it ended. The JSON of a legacy pair and an HDF5 file
#: have all of a run's metadata in one set, header and end alike; these tell the
#: end block from the header. An HDF5 file from format 3.0 on lists the keys of each.
_END_KEYS = ('ended_at', 'total_samples', 'duration_s', 'end_reason', 'marks_unwritten',
             'rows_unwritten', 'replaced_rows')
_END_BLOCKS = ('instrument_state.', 'read_back.', 'spot_stats.', 'statistics.', 'sweep_result.',
               'sweep_incomplete.', 'vdp_result.', 'current_used.', 'test_state.', 'test_result.',
               'test_steps.', 'self_test_of_ranges_used.')

_CHUNK = 1 << 20
_ROWS = 4096

#: How much of each end of a file is read to find its blocks, in bytes. A
#: header is about 2 kB and an end block about 1 kB.
_END_BYTES = 1 << 14


class GivenFile:
    """A data file somebody handed over: its name and its bytes, no path."""

    def __init__(self, name: str, data: bytes):
        self.name = name
        self._data = data

    def __str__(self) -> str:
        return self.name

    @property
    def size(self) -> int:
        return len(self._data)

    def open(self, mode: str = 'rb') -> BinaryIO:
        return io.BytesIO(self._data)


Source = Union[Path, GivenFile]


class Unreadable(Exception):
    """The file cannot be read back; the message says why."""


class TooLarge(Exception):
    """The file's text is longer than the caller will take."""


def read_text(path: Source, limit: int) -> str:
    """The text of a ``.csv``, ``.csv.gz`` or ``.h5`` result, as the run wrote
    it (``as_written``), at most ``limit`` characters of it: a small archive
    can hold a very long run."""
    out, length = [], 0
    for piece in _pieces(path):
        length += len(piece)
        if length > limit:
            raise TooLarge()
        out.append(piece)
    return ''.join(as_written(io.StringIO(''.join(out))))


def read_lines(path: Source) -> Iterator[str]:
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


def read_ends(path: Source) -> List[str]:
    """The lines of the file without its rows: the header, the column names,
    and the end block if there is one. As quick for a long run as for a short
    one, unless it is compressed."""
    if path.name.endswith('.h5'):
        return list(io.StringIO(''.join(_hdf5_pieces(path, rows=False)), newline=None))
    with _damage_named(path), _opened(path) as handle:
        head, tail = _both_ends(handle)
    lines = head.split('\n')
    header, footer = _blocks_beside(path, head)
    if header:
        lines, tail = f"{header}{lines[0]}\n{footer}".split('\n'), None
    if tail is not None:
        # The first piece ends, and the last begins, in the middle of a line.
        first, last = lines[:-1], tail.split('\n')[1:]
        if all(map(_in_a_block, first)) or all(map(_in_a_block, last)):
            return list(_without_rows(as_written(read_lines(path))))    # a block longer than its piece
        lines = first + last
    return list(_without_rows(as_written(line + '\n' for line in lines)))


def _in_a_block(line: str) -> bool:
    return line.startswith(('#', '"#')) or not line.strip()


def _without_rows(lines: Iterable[str]) -> Iterator[str]:
    lines = (line for line in lines if line.strip())
    for line in lines:
        yield line
        if not line.startswith('#'):
            break
    # No row begins with a #, so the first line that does opens the end block.
    yield from dropwhile(lambda line: not line.startswith('#'), lines)


def _both_ends(handle: BinaryIO) -> Tuple[str, Optional[str]]:
    """The first and the last ``_END_BYTES`` of a stream; a shorter stream
    whole, and None."""
    start = handle.read(2 * _END_BYTES)
    if len(start) < 2 * _END_BYTES:
        return _text(start), None
    if isinstance(handle, gzip.GzipFile):
        tail = start
        for piece in iter(lambda: handle.read(_CHUNK), b''):
            tail = (tail + piece)[-_END_BYTES:]
    else:
        handle.seek(-_END_BYTES, io.SEEK_END)
        tail = handle.read()
    return _text(start[:_END_BYTES]), _text(tail[-_END_BYTES:])


def _text(data: bytes) -> str:
    return data.decode('utf-8-sig', 'replace').replace('\r\n', '\n').replace('\r', '\n')


@contextmanager
def _opened(path: Source) -> Iterator[BinaryIO]:
    with path.open('rb') as handle:
        yield gzip.GzipFile(fileobj=handle) if path.name.endswith('.csv.gz') else handle


def _pieces(path: Source) -> Iterator[str]:
    if path.name.endswith('.h5'):
        yield from _hdf5_pieces(path)
        return
    with _damage_named(path), _opened(path) as handle, \
            io.TextIOWrapper(handle, encoding='utf-8-sig', errors='replace') as text:
        first = text.read(_CHUNK)
        header, footer = _blocks_beside(path, first)
        yield header + first
        yield from iter(lambda: text.read(_CHUNK), '')
        yield footer


def _blocks_beside(path: Source, head: str) -> Tuple[str, str]:
    """The header and the end block of a legacy pair, whose CSV has neither.
    ``head``: how the file begins. Both are empty for any other file."""
    if head.startswith('#') or not isinstance(path, Path) or not path.name.endswith('.csv'):
        return '', ''
    return _blocks(legacy_metadata(path))


def _blocks(metadata: Mapping[str, Any], header: Optional[List[str]] = None,
            footer: Optional[List[str]] = None) -> Tuple[str, str]:
    """A run's whole metadata as the text of its two blocks. ``header`` and
    ``footer``: the keys of each, where the file has them."""
    metadata = dict(metadata)
    if header is None:
        footer = [key for key in metadata if key in _END_KEYS or key.startswith(_END_BLOCKS)]
        header = [key for key in metadata if key not in footer and key != 'units'] + (
            ['units'] if 'units' in metadata else [])
    if 'units' in metadata:
        metadata['units'] = ','.join(metadata['units'])
    head, end = (''.join(_metadata_line(key, metadata[key]) for key in keys)
                 for keys in (header, footer or ()))
    return head, f"{_CSV_END_MARKER}\n{end}" if end else ''


@contextmanager
def _damage_named(path: Source) -> Iterator[None]:
    try:
        yield
    except (gzip.BadGzipFile, EOFError, zlib.error) as e:
        raise Unreadable(f"{path.name} is damaged or cut off: {e}") from e


def _hdf5_pieces(path: Source, rows: bool = True) -> Iterator[str]:
    """What ``Hdf5Exporter`` wrote, as ``CsvExporter`` would have."""
    try:
        import h5py
    except ImportError as e:
        raise Unreadable("HDF5 files need the h5py package, which is not installed here") from e
    try:
        file = h5py.File(path if isinstance(path, Path) else path.open(), 'r')
    except OSError as e:
        # Also a run still going: HDF5 will not share a file being written.
        raise Unreadable(f"{path.name} cannot be opened. It is still being written, "
                         f"or its run was cut off: {e}") from e
    with file:
        attributes = {key: _plain(value) for key, value in file.attrs.items()}
        columns = attributes.pop('columns', None)
        if columns is None or 'data' not in file:
            raise Unreadable(f"{path.name} is not a ResistaMet file")
        header, footer = _blocks(attributes, attributes.pop('header_keys', None),
                                 attributes.pop('footer_keys', None))
        yield header
        yield _rows([columns])
        data = file['data'] if rows else ()
        for start in range(0, len(data), _ROWS):
            yield _rows([cell.decode('utf-8', 'replace') if isinstance(cell, bytes) else cell for cell in row]
                        for row in data[start:start + _ROWS].tolist())
        yield footer


def _rows(rows) -> str:
    return ''.join(map(_csv_line, rows))


def _plain(value):
    """An attribute as the Python value it was: h5py answers in numpy's."""
    return value.tolist() if hasattr(value, 'tolist') else value
