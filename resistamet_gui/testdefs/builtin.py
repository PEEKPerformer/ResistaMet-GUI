"""The tests shipped with the program.

Data only. A change to any text or value here is a new version of that test:
files cite the version and the hash, and ``tests/test_testdefs_builtin.py``
holds the two together.
"""
from .definition import Definition, Fixed, HandStep, Input, Open, Plot

_NO_LEAD_VALUE = Fixed(value=0.0, reason="A 4-wire reading has no lead resistance to subtract.")
_ONE_RANGE = Fixed(value=False, reason=(
    "A change of range during the run puts a step in the readings that is not the sample's."))
_NO_FILTER = Fixed(value=False, reason=(
    "An averaged reading spans several conversions and rounds off a step."))
_REPEAT_FILTER = Fixed(value='repeat', reason=(
    "A moving filter carries earlier readings into later ones."))

STANDARD_RESISTOR = Definition(
    id='standard_resistor_check', title="Standard-resistor check", version=1,
    mode='resistance',
    purpose=(
        "Measures a resistor of known value and says whether the reading agrees with it, within "
        "the resistor's tolerance and the instrument's one-year accuracy."),
    does_not=[
        "It is not a calibration. It checks one resistance, on one range, on one day.",
        "It does not check the voltage and current sources by themselves."],
    procedure=[
        "Connect the resistor with four leads: Force HI and Sense HI on one terminal, Force LO "
        "and Sense LO on the other."],
    fixed={
        'res_measurement_type': Fixed(value='4-wire', reason=(
            "The leads' resistance stays out of the reading.")),
        'res_cable_null': _NO_LEAD_VALUE,
        'res_offset_comp': Fixed(value=True, reason=(
            "Cancels thermal voltages, and is a condition of the datasheet accuracy used.")),
        'auto_zero': Fixed(value='on', reason=(
            "The reading is compared with an absolute value, so the zero must not drift.")),
        'nplc': Fixed(value=1.0, reason="The datasheet accuracy is stated for 1 PLC."),
    },
    open={
        'res_auto_range': Open(suggested=False, note=(
            "On, the instrument chooses the current itself: up to 100 mA below 20 Ω, and 1 A "
            "below 2 Ω on the 3 A models")),
        'res_test_current': Open(suggested=1e-3, note=(
            "It puts I²R into the resistor: 100 mA into 10 Ω is 0.1 W. Stay well under its rating, "
            "or it warms and drifts")),
        'res_voltage_compliance': Open(suggested=2.0, note=(
            "Sets the range: a little above the voltage expected")),
    },
    inputs={
        'nominal_ohm': Input(label="Nominal value", unit='Ω', above=0.0),
        'tolerance_pct': Input(label="Tolerance of the resistor", unit='%', at_least=0.0),
        'standard': Input(label="Which resistor", kind='text', optional=True,
                          note="Its serial number or label"),
        'coverage_k': Input(label="Coverage factor k", default=1.0, at_least=1.0, note=(
            "The instrument's accuracy is the datasheet limit, taken as one standard "
            "uncertainty; k multiplies it and the scatter of the mean")),
        'readings': Input(label="Readings", kind='whole number', default=20, at_least=2),
    },
    prechecks=['expected_voltage', 'resistor_power'],
    confirms=['sense', 'offset_compensation'],
    asks="Is the resistor connected, with four leads?",
    ends_after='readings',
    calculator='standard_resistor', headline="Deviation from nominal",
    plot=Plot(x='elapsed_s', y='R_ohm'),
    records={
        'mean_ohm': "mean of the usable readings",
        'sd_ohm': "their standard deviation",
        'n': "readings used",
        'n_excluded': "readings left out: in compliance, or not a number",
        'power_W': "the most power in the resistor, V times I of one reading",
        'accuracy_ohm': "the instrument's one-year accuracy at this reading",
        'deviation_ohm': "mean minus nominal",
        'limit_ohm': "tolerance plus k times the combined uncertainty; a larger deviation fails",
    },
    instrument_log=True)

FILM_SHEET_RESISTANCE = Definition(
    id='film_sheet_resistance', title="Film sheet resistance (four-point)", version=1,
    mode='four_point',
    purpose=(
        "Measures the sheet resistance of a film at one place with an in-line four-point probe, "
        "and its resistivity when the thickness is known."),
    does_not=[
        "It does not correct for a probe near an edge. With a spot's position entered, the size "
        "of the effect is reported and recorded.",
        "The stated uncertainty leaves out the probe spacing, the thickness and the position.",
        "It does not tell a uniform film from an uneven one: that takes several spots."],
    procedure=["Lower the probe onto the film, away from its edges."],
    fixed={
        'fpp_delta_mode': Fixed(value=True, reason=(
            "Each reading is taken with the current both ways, so thermal voltages cancel.")),
        'fpp_model': Fixed(value='thin_film', reason="Rs = K α V/I, for a sheet thinner than the "
                                                     "probe spacing."),
        'fpp_k_factor': Fixed(value=4.532, reason="π/ln 2, for a sheet much wider than the probe."),
        'fpp_alpha': Fixed(value=1.0, reason=(
            "A correction comes from the size entered, not from a typed factor. With a size "
            "entered the ASTM F84 factors replace K and α.")),
    },
    open={
        'fpp_current': Open(note="Large enough for a steady voltage, small enough not to warm "
                                 "the film"),
        'fpp_voltage_compliance': Open(),
        'fpp_samples': Open(suggested=20),
        'fpp_spacing_cm': Open(note="Of the probe head in use"),
        'fpp_thickness_um': Open(note="0: sheet resistance only"),
        'fpp_diameter_cm': Open(note="Diameter or width of the sample; 0: taken as infinite"),
        'fpp_geometry': Open(),
    },
    prechecks=['thin_sheet', 'sheet_size'],
    confirms=['sense', 'filter'],
    calculator='spot_mean', headline="Sheet resistance",
    plot=Plot(x='elapsed_s', y='Rs_ohm_sq'),
    records={
        'n': "readings used",
        'n_excluded': "readings left out for being in compliance",
        'rsd_pct': "standard deviation of the readings, in % of their mean",
    },
    further_reading=["ASTM F84, for silicon wafers: the source of the size, thickness and "
                     "temperature factors."])

VAN_DER_PAUW = Definition(
    id='van_der_pauw', title="Van der Pauw (F76)", version=1, mode='vdp',
    purpose=(
        "Measures the sheet resistance of a flat sample of any outline from four contacts on its "
        "edge, by ASTM F76 Method A: four wirings, each with the current both ways."),
    does_not=[
        "The reciprocity check compares wirings that must agree on any linear sample. It catches "
        "drift, a bad contact and a wrong wiring; it does not show that the film is uniform.",
        "It does not measure the Hall coefficient."],
    procedure=[
        "Number the contacts 1 to 4 counter-clockwise around the edge.",
        "The run stops four times with the output off and says which leads go where."],
    fixed={
        'auto_zero': Fixed(value='on', reason="The result is an absolute value."),
        'vdp_voltage_range_auto': Fixed(value=True, reason=(
            "The wirings can give very different voltages; each is read on the range that "
            "suits it.")),
    },
    open={
        'vdp_current': Open(note="The same for all four wirings"),
        'vdp_voltage_compliance': Open(),
        'vdp_readings_per_polarity': Open(suggested=5),
        'vdp_settling_s': Open(),
        'vdp_thickness_cm': Open(note="0: sheet resistance only"),
    },
    confirms=['sense'],
    calculator='vdp_f76', headline="Sheet resistance",
    records={
        'reciprocity_difference_pct': "difference between the two halves of the F76 result, in % "
                                      "of their mean",
        'reciprocity_limit_pct': "the most F76 allows",
    },
    further_reading=["ASTM F76, Method A."])

IV_CONTACT_CHECK = Definition(
    id='iv_contact_check', title="I-V / contact check", version=1, mode='sweep',
    purpose=(
        "Sweeps a small voltage through zero, up and back, to see whether the current follows "
        "Ohm's law through the contacts."),
    does_not=[
        "It does not separate the contacts from the sample: the resistance is of both, and of "
        "the leads.",
        "It gives no pass or fail. How straight is straight enough depends on the experiment."],
    procedure=["Connect the sample through the two contacts to be checked."],
    fixed={
        'sweep_source': Fixed(value='voltage', reason=(
            "The voltage across a sample of unknown resistance stays within the sweep.")),
        'sweep_measurement_type': Fixed(value='2-wire', reason=(
            "The contacts are what is being checked, so they stay in the reading.")),
        'sweep_direction': Fixed(value='up_down', reason=(
            "A sample that warms or charges gives a different line on the way back.")),
        'filter_type': _REPEAT_FILTER,
    },
    open={
        'sweep_start': Open(suggested=-0.1),
        'sweep_stop': Open(suggested=0.1),
        'sweep_step': Open(suggested=0.01),
        'sweep_compliance': Open(suggested=0.01, note="The most current the sample may see, in A"),
        'sweep_delay': Open(),
    },
    prechecks=['both_polarities'],
    confirms=['sense'],
    calculator='iv_line', headline="Resistance from the slope",
    plot=Plot(x='V_source', y='I_meas'),
    records={
        'n': "points used, both directions",
        'n_excluded': "points left out: in compliance, or not a number",
        'offset': "measured quantity where the sourced one is zero",
        'offset_unit': "its unit",
        'nonlinearity_pct': "largest departure of a cubic through the points from the line, in % "
                            "of the span measured",
        'curved': "whether scatter alone would give such a departure less than once in 100",
        'hysteresis_pct': "largest difference between the way up and the way back, in % of the "
                          "span measured",
        'up_ohm': "resistance from the way up alone",
        'down_ohm': "resistance from the way back alone",
    })

RESISTANCE_OVER_TIME = Definition(
    id='resistance_over_time', title="Resistance over time", version=1, mode='resistance',
    purpose="Follows a resistance at a steady current and gives its change from start to end.",
    does_not=[
        "It does not say why the resistance changed. Log a temperature sensor beside it if "
        "warming is possible.",
        "The two means say nothing about what happened between them; the rows do."],
    procedure=["Let the run last at least two windows, then stop it."],
    fixed={
        'res_auto_range': _ONE_RANGE,
        'filter_type': _REPEAT_FILTER,
        'res_cable_null': Fixed(value=0.0, reason=(
            "A lead resistance kept in the profile from another day would be subtracted from "
            "every 2-wire reading.")),
    },
    open={
        'res_measurement_type': Open(suggested='4-wire', note=(
            "2-wire leaves changes in the leads and contacts in the reading")),
        'res_test_current': Open(),
        'res_voltage_compliance': Open(note="Sets the range: a little above the largest voltage "
                                            "expected"),
        'auto_zero': Open(suggested='on', note="'once' is faster and lets the zero drift"),
        'sampling_rate': Open(),
    },
    inputs={'window_s': Input(label="Window at each end", unit='s', default=30.0, above=0.0)},
    confirms=['sense', 'filter', 'offset_compensation'],
    calculator='resistance_change', headline="Change in resistance",
    plot=Plot(x='elapsed_s', y='R_ohm'),
    records={
        'start_ohm': "mean over the first window",
        'start_from_s': "where that window began",
        'start_to_s': "and ended",
        'start_n': "readings in it",
        'end_ohm': "mean over the last window",
        'end_from_s': "where that window began",
        'end_to_s': "and ended",
        'end_n': "readings in it",
        'min_ohm': "smallest reading of the run",
        'max_ohm': "largest reading of the run",
        'n_excluded': "readings left out: in compliance, or not a number",
    })

_STRAIN = dict(
    procedure=[
        "Mount the sample at zero strain and start. Wait at least the baseline time.",
        "At each step type the new strain as you begin to apply it, then hold it. The settling "
        "time after each entry is left out of the means.",
        "End with a step back to 0: its ΔR/R0 is the shift of the baseline."],
    inputs={
        'baseline_s': Input(label="Baseline", unit='s', default=30.0, above=0.0,
                            note="The time before the first step that R0 is the mean of"),
        'settle_s': Input(label="Settling after each step", unit='s', default=5.0, at_least=0.0),
    },
    confirms=['sense', 'filter', 'offset_compensation'],
    step=HandStep(quantity='strain', unit='%'),
    calculator='gauge_factor', headline="Gauge factor",
    plot=Plot(x='step_strain_pct', y='step_dR_R0'),
    records={
        'baseline_ohm': "R0, the mean of the baseline",
        'baseline_from_s': "its first reading",
        'baseline_to_s': "its last reading",
        'baseline_n': "readings in it",
        'step_strain_pct': "the strains entered, in %",
        'step_ohm': "mean resistance at each",
        'step_sd_ohm': "standard deviation at each",
        'step_n': "readings in each mean",
        'step_dR_R0': "ΔR/R0 at each",
        'steps_left_out': "steps with fewer than two readings after settling; not fitted",
        'strain_from_pct': "smallest strain fitted, in %",
        'strain_to_pct': "largest strain fitted, in %",
        'r_squared': "r² of the fitted line",
        'intercept': "ΔR/R0 of the fitted line at zero strain",
        'n_excluded': "readings left out: in compliance, or not a number",
    },
    further_reading=[
        "IEC 63203-401-1:2023 covers stretchable resistive strain sensors. This test does not "
        "claim to follow it."])

_STRAIN_LIMITS = [
    "It does not measure hysteresis, response time or the loss of peak response over cycles: "
    "those need a strain signal logged with every reading, and here the strain is typed in.",
    "The strain entered is taken as exact, and as the strain of the sample, not of the grips.",
    "A change of temperature reads as strain."]

PIEZORESISTIVE = Definition(
    id='piezoresistive_response', title="Piezoresistive response", version=1, mode='resistance',
    purpose=(
        "Follows the resistance of a sample held at a series of strains, at constant current and "
        "with four leads, and gives ΔR/R0 at each and the gauge factor."),
    does_not=_STRAIN_LIMITS,
    fixed={
        'res_measurement_type': Fixed(value='4-wire', reason=(
            "Contacts and leads that move with the sample stay out of the reading.")),
        'res_cable_null': _NO_LEAD_VALUE,
        'res_auto_range': _ONE_RANGE,
        'res_offset_comp': Fixed(value=False, reason=(
            "Each compensated reading is made of two, at two currents, while the sample may be "
            "moving. A steady thermal voltage cancels in ΔR.")),
        'filter_enabled': _NO_FILTER,
    },
    open={
        'res_test_current': Open(note="1 to 100 µA in papers that source a current"),
        'res_voltage_compliance': Open(note="Sets the range: a little above the voltage at the "
                                            "largest strain"),
        'sampling_rate': Open(suggested=10.0),
        'auto_zero': Open(suggested='on', note="'once' is faster and lets the zero drift"),
    },
    **_STRAIN)

PIEZORESISTIVE_VOLTAGE = Definition(
    id='piezoresistive_response_voltage', title="Piezoresistive response, constant voltage",
    version=1, mode='source_v',
    purpose=(
        "Follows the resistance of a sample held at a series of strains, at constant voltage and "
        "with two leads, and gives ΔR/R0 at each and the gauge factor. Papers that state how they "
        "drove a strain sensor mostly did it this way."),
    does_not=[
        "It is always 2-wire: the program sources a voltage no other way. The contacts and leads "
        "are in R, and a contact that changes with strain reads as the sample's response.",
        *_STRAIN_LIMITS],
    fixed={'vsource_current_range_auto': _ONE_RANGE, 'filter_enabled': _NO_FILTER},
    open={
        'vsource_voltage': Open(suggested=1.0, note="Often 1 V or 5 V in papers"),
        'vsource_current_compliance': Open(note="Sets the range: a little above the largest "
                                                "current expected"),
        'sampling_rate': Open(suggested=10.0),
        'auto_zero': Open(suggested='on', note="'once' is faster and lets the zero drift"),
    },
    **_STRAIN)

#: In the order a client should list them.
BUILTIN = (FILM_SHEET_RESISTANCE, VAN_DER_PAUW, IV_CONTACT_CHECK, RESISTANCE_OVER_TIME,
           PIEZORESISTIVE, PIEZORESISTIVE_VOLTAGE, STANDARD_RESISTOR)
