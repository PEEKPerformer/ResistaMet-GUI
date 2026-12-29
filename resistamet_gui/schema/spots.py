"""A sample's outline and a spot on it, as a run request describes them.

A four-point-probe characterisation is several placements of the probe on one
sample. A *spot* is one placement; a *map* is the set of runs that share a
``map_id``. See ``docs/design/four_point_probe_spots.md``.

Lengths are millimetres, measured from the centre of the sample. A rectangle's
``length_mm`` lies along x and its ``width_mm`` along y, and an array angle of
0 degrees points along x -- the arrangement of the Smits table, whose ``D`` is
the width (``calculations_geometry.rectangle_factor`` uses the same
convention).

No Qt, no pyvisa: importable from anywhere.
"""
import math
from typing import Annotated, Any, Dict, List, Literal, Optional

from pydantic import (AliasChoices, BaseModel, ConfigDict, Field, StringConstraints,
                      model_validator)

#: A map id becomes part of a file name (``<map_id>_map.json``) and of a URL,
#: so it is a plain token: no separators, no dots, nothing a path could be
#: built from.
MAP_ID_PATTERN = r'^[A-Za-z0-9_-]{1,64}$'

#: A label is written into a ``# key: value`` header line, so it must stay on
#: that line: no control characters.
LABEL_PATTERN = r'^[^\x00-\x1f\x7f]+$'

#: Modes whose runs may carry a spot. The spot and map model is four-point
#: only until a second mode needs it.
SPOT_MODES = ('four_point',)

#: Which dimensions each shape is described by.
_DIMENSIONS = {
    'unbounded': (),
    'circle': ('diameter_mm',),
    'rectangle': ('width_mm', 'length_mm'),
}


class SampleGeometry(BaseModel):
    """The lateral outline of a thin sample with insulating edges.

    ``unbounded`` means a sheet large enough that its edges do not matter,
    which is what the software assumed before it knew about outlines.
    """

    model_config = ConfigDict(extra='forbid')

    shape: Literal['unbounded', 'circle', 'rectangle'] = 'unbounded'
    diameter_mm: Optional[float] = Field(default=None, gt=0.0, allow_inf_nan=False)
    width_mm: Optional[float] = Field(default=None, gt=0.0, allow_inf_nan=False)
    length_mm: Optional[float] = Field(default=None, gt=0.0, allow_inf_nan=False)

    @model_validator(mode='after')
    def _dimensions_match_the_shape(self):
        needed = _DIMENSIONS[self.shape]
        for name in ('diameter_mm', 'width_mm', 'length_mm'):
            value = getattr(self, name)
            if name in needed and value is None:
                raise ValueError(f"a {self.shape} sample needs {name}")
            # A dimension the shape does not have is refused rather than
            # ignored: a stray width on a circle is more likely a wrong shape
            # than a number nobody meant.
            if name not in needed and value is not None:
                raise ValueError(f"a {self.shape} sample has no {name}")
        return self


class SpotRequest(BaseModel):
    """One placement of the probe, as the client describes it.

    The position is optional -- a spot can be a label and nothing more -- but
    ``x_mm`` and ``y_mm`` only mean something together. ``angle_deg`` is the
    direction of the probe array, anticlockwise from +x; absent, the run uses
    the ``fpp_array_angle_deg`` setting.
    """

    model_config = ConfigDict(extra='forbid')

    map_id: str = Field(pattern=MAP_ID_PATTERN)
    index: int = Field(ge=0, le=9999)
    # Stripped first: the header reader strips a value, so a label with outer
    # spaces would read back different and one of only spaces would read back
    # empty. After stripping, "at least one character" means a visible one.
    label: Annotated[str, StringConstraints(
        strip_whitespace=True, min_length=1, max_length=80, pattern=LABEL_PATTERN)]
    x_mm: Optional[float] = Field(default=None, allow_inf_nan=False)
    y_mm: Optional[float] = Field(default=None, allow_inf_nan=False)
    angle_deg: Optional[float] = Field(default=None, ge=-360.0, le=360.0, allow_inf_nan=False)

    @model_validator(mode='after')
    def _position_is_a_pair(self):
        if (self.x_mm is None) != (self.y_mm is None):
            raise ValueError("a spot position needs both x_mm and y_mm")
        return self

    @property
    def has_position(self) -> bool:
        return self.x_mm is not None and self.y_mm is not None


class TwoPointCalibration(BaseModel):
    """Two image points a known distance apart: the scale of a photograph of
    a sample that has no outline to fit. Pixel coordinates of the image as it
    was taken, x to the right and y down, origin at its top-left corner."""

    model_config = ConfigDict(extra='forbid')

    x1_px: float = Field(ge=-1e6, le=1e6, allow_inf_nan=False)
    y1_px: float = Field(ge=-1e6, le=1e6, allow_inf_nan=False)
    x2_px: float = Field(ge=-1e6, le=1e6, allow_inf_nan=False)
    y2_px: float = Field(ge=-1e6, le=1e6, allow_inf_nan=False)
    distance_mm: float = Field(gt=0.0, le=1e5, allow_inf_nan=False)

    @model_validator(mode='after')
    def _two_different_points(self):
        if self.x1_px == self.x2_px and self.y1_px == self.y2_px:
            raise ValueError("the two calibration points are the same point")
        return self


class MapImageRegistration(BaseModel):
    """Where a map's photograph sits on the sample: numbers, never pixels.

    The image's centre is at (``centre_x_mm``, ``centre_y_mm``) in sample
    coordinates (millimetres from the sample's centre, y up), one image pixel
    is ``mm_per_px`` wide, and the image is turned ``rotation_deg``
    anticlockwise as seen on the sample. ``sha256`` names the image the
    numbers were fitted to, so they cannot end up beside another picture.
    ``calibrated`` says the scale is real -- fitted to the outline or set from
    two points -- rather than the placeholder a fresh image starts with.
    """

    model_config = ConfigDict(extra='forbid')

    sha256: str = Field(pattern=r'^[0-9a-f]{64}$')
    image_width_px: int = Field(ge=1, le=100_000)
    image_height_px: int = Field(ge=1, le=100_000)
    mm_per_px: float = Field(gt=0.0, le=1000.0, allow_inf_nan=False)
    centre_x_mm: float = Field(ge=-1e5, le=1e5, allow_inf_nan=False)
    centre_y_mm: float = Field(ge=-1e5, le=1e5, allow_inf_nan=False)
    rotation_deg: float = Field(ge=-360.0, le=360.0, allow_inf_nan=False)
    calibrated: bool = False
    calibration: Optional[TwoPointCalibration] = None


class MapEditRequest(BaseModel):
    """A decision about a spot that has been measured (``PATCH /maps/{id}``).

    ``file`` is the run that stands for the spot, as the map names it, so a
    client that has not heard of a newer run cannot decide about that one.
    ``exclude`` leaves the spot out of the map's mean and needs a reason;
    ``restore`` takes that back. ``rename`` and ``move`` correct what was
    entered; the readings and Rs stay as they are in every case. ``use`` names
    a run that does not stand for its spot, and makes it.
    """

    model_config = ConfigDict(extra='forbid')

    action: Literal['exclude', 'restore', 'rename', 'move', 'use']
    file: str = Field(min_length=1, max_length=255)
    reason: Optional[Annotated[str, StringConstraints(
        strip_whitespace=True, min_length=1, max_length=200, pattern=LABEL_PATTERN)]] = None
    label: Optional[Annotated[str, StringConstraints(
        strip_whitespace=True, min_length=1, max_length=80, pattern=LABEL_PATTERN)]] = None
    x_mm: Optional[float] = Field(default=None, allow_inf_nan=False)
    y_mm: Optional[float] = Field(default=None, allow_inf_nan=False)

    @model_validator(mode='after')
    def _says_what_the_action_needs(self):
        needed = {'exclude': {'reason'}, 'restore': set(), 'rename': {'label'},
                  'move': {'x_mm', 'y_mm'}, 'use': set()}[self.action]
        given = {name for name in ('reason', 'label', 'x_mm', 'y_mm')
                 if getattr(self, name) is not None}
        if given != needed:
            what = ' and '.join(sorted(needed)) or 'nothing more'
            raise ValueError(f"to {self.action} a spot takes {what}")
        return self


class SpotPreflightRequest(BaseModel):
    """A four-point run request without the run: whose profile, which
    overrides, and -- optionally -- which spot. ``user`` is accepted for
    ``username``, the name the map routes use."""

    model_config = ConfigDict(extra='forbid')

    username: str = Field(min_length=1, validation_alias=AliasChoices('username', 'user'))
    overrides: Dict[str, Any] = Field(default_factory=dict)
    spot: Optional[SpotRequest] = None


class AppliedCorrection(BaseModel):
    """How a run's rows get Rs and rho from V and I, in terms a person can check.

    ``Rs = factor x V/I``, with everything the rows apply in ``factor``; it is
    absent when they have no finite Rs. ``method`` is the file header's
    ``params.method``: ``f84`` as soon as one of ``f84_inputs`` is set,
    otherwise ``legacy``, where ``factor`` is ``k_factor`` x ``alpha`` (alpha
    absent when ``fpp_model`` has none in Rs).

    ``thickness_ratio`` is t/s, absent without a thickness.
    ``thickness_term`` is the F(t/s) the rows apply, absent when they apply
    none. ``thickness_error`` is what that costs, a fraction of Rs and rho:
    present when t/s is 0.4 or more, where F84 X1.3 stops calling the term 1,
    and the rows leave it out.

    ``rho_from``: ``thickness`` is rho = Rs x t, ``bulk`` is 2 pi s x V/I, and
    ``none`` is no rho for want of a thickness, ``outside_f84`` for a silicon
    temperature the standard has no coefficients for. With ``temperature_c``
    and ``dopant_type`` rho is the value at 23 C; Rs never is.
    """

    model_config = ConfigDict(extra='forbid', ser_json_inf_nan='null')

    method: Literal['legacy', 'f84']
    f84_inputs: List[Literal['size', 'shape', 'temperature']] = Field(default_factory=list)
    factor: Optional[float] = None
    k_factor: Optional[float] = None
    alpha: Optional[float] = None
    thickness_ratio: Optional[float] = None
    thickness_term: Optional[float] = None
    thickness_error: Optional[float] = None
    rho_from: Literal['thickness', 'bulk', 'none', 'outside_f84']
    temperature_c: Optional[float] = None
    dopant_type: Optional[Literal['n', 'p']] = None


class SpotPreflight(BaseModel):
    """What a four-point run with these settings would record about a spot.

    ``geometry_factor`` is the closed-form lateral factor with the probe at
    the centre of ``sample``, pointing along ``angle_deg``: pi / ln 2 for an
    unbounded sheet, absent when the probe does not fit on the sample.
    ``factor_rows`` is the lateral factor the run's rows would apply (the
    table look-up or K*alpha, thickness term divided out), absent when the
    rows have no finite Rs. ``correction`` says how the rows get there.
    ``centre_error`` is what comes of the two not being the same: how far Rs is
    off, as a fraction, with the probe at the centre of ``sample``. It is
    nothing when the rows are corrected for that sample, and 7.6 % on a 10 mm
    square taken for an endless sheet.

    The rest describes the spot's position and is absent -- ``checked`` false
    -- when no spot was given, the spot has no position or the sample no
    edges. The values are the ones the file header's ``spot`` block and the
    ``geometry_warning`` event carry; the errors are fractions.
    """

    model_config = ConfigDict(extra='forbid', ser_json_inf_nan='null')

    sample: SampleGeometry
    spacing_mm: float
    angle_deg: float
    edge_warn_pct: float
    geometry_factor: Optional[float] = None
    factor_rows: Optional[float] = None
    correction: AppliedCorrection
    centre_error: Optional[float] = None
    checked: bool = False
    off_sample: bool = False
    near_edge: bool = False
    edge_clearance_s: Optional[float] = None
    factor_here: Optional[float] = None
    factor_centre: Optional[float] = None
    relative_error: Optional[float] = None
    relative_error_rows: Optional[float] = None
    compared_with: Optional[Literal['rows', 'centre']] = None
    #: What the run would say: the refusal, or the near-edge warning.
    message: Optional[str] = None


def check_spot_mode(mode: str) -> None:
    """Raise ``ValueError`` when a run of ``mode`` may not carry a spot."""
    if mode not in SPOT_MODES:
        raise ValueError(f"a spot belongs to a four_point run, not '{mode}'")


#: Legacy ``fpp_geometry`` value -> length / width of the rectangle it names.
_LEGACY_ASPECT = {'square': 1.0, 'rectangle_2': 2.0, 'rectangle_3': 3.0, 'rectangle_4': 4.0}


def legacy_sample_geometry(measurement: Dict[str, Any]) -> SampleGeometry:
    """The outline ``fpp_geometry`` and ``fpp_diameter_cm`` describe.

    These two keys feed the F84 and Smits table look-ups. ``fpp_diameter_cm``
    is the circle's diameter or, for the rectangles, the Smits ``D`` -- the
    side across the probe array -- with the named aspect ratio giving the side
    along it. A diameter of 0 means "treat the specimen as infinite".
    """
    lateral_mm = float(measurement.get('fpp_diameter_cm') or 0.0) * 10.0
    if not lateral_mm > 0:
        return SampleGeometry(shape='unbounded')
    legacy_shape = str(measurement.get('fpp_geometry') or 'circle')
    if legacy_shape == 'circle':
        return SampleGeometry(shape='circle', diameter_mm=lateral_mm)
    if legacy_shape not in _LEGACY_ASPECT:
        raise ValueError(f"unknown fpp_geometry '{legacy_shape}'")
    return SampleGeometry(shape='rectangle', width_mm=lateral_mm,
                          length_mm=_LEGACY_ASPECT[legacy_shape] * lateral_mm)


def sample_geometry_from_settings(measurement: Dict[str, Any]) -> SampleGeometry:
    """The sample outline a four-point run's settings describe.

    The ``fpp_sample_*`` keys when a shape has been chosen; otherwise the
    legacy keys, so a profile written before outlines existed describes the
    same sample it always did. Only the dimensions the chosen shape has are
    read: a form keeps the width of a rectangle around after the operator
    switches to a circle, and that is not an error.

    Raises ``ValueError`` (pydantic's ``ValidationError`` is one) when the
    shape's dimensions are missing.
    """
    shape = str(measurement.get('fpp_sample_shape') or 'unbounded')
    if shape == 'unbounded':
        return legacy_sample_geometry(measurement)
    dimensions = {}
    for name in _DIMENSIONS.get(shape, ()):
        value = float(measurement.get(f'fpp_sample_{name}') or 0.0)
        # 0 is the profile's "not entered"; the model reports it as missing.
        dimensions[name] = value if value > 0 else None
    return SampleGeometry(shape=shape, **dimensions)


def same_outline(first: SampleGeometry, second: SampleGeometry) -> bool:
    """Equal up to the rounding of a cm -> mm conversion."""
    if first.shape != second.shape:
        return False
    return all(
        math.isclose(getattr(first, name), getattr(second, name), rel_tol=1e-9)
        for name in _DIMENSIONS[first.shape]
    )
