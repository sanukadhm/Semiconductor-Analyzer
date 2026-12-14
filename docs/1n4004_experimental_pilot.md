# 1N4004 experimental-data pilot

**Status:** verified archive provenance, exploratory experimental inspection  
**Model comparison:** exploratory only; no parameter fitting

## Dataset provenance

The pilot uses the supplied `diode-iv-measurements-main` archive. The repository
archive identifies the repository data as measurements of common diodes rather
than datasheet typicals or simulations and states that each CSV was recorded
with a Rohde & Schwarz NGU411 source-measure unit.

| Item | Recorded value |
| --- | --- |
| Repository/archive | `diode-iv-measurements-main` |
| Publisher/licence holder | Spitzlsperger Technologies GmbH (`blueberrye.io`) |
| Original source archive | `diode-iv-measurements-main.zip` (used for provenance; not redistributed) |
| Archive SHA-256 | `CCB094F8133FC572DD363598774AB0827FA561A19FA15F4EDF5EB4D3A56EB7DA` |
| Pilot CSV | `data/experimental/1n4004_forward/1n4004_forward.csv` |
| CSV SHA-256 | `FA9B50010B3C276AA917238742A2D9D1E02B38139B848358D6FD54EA2F1414B4` |
| Instrument | Rohde & Schwarz NGU411 |
| Device | 1N4004, Si rectifier |
| Data licence | CC BY 4.0 |
| Original measurement scripts licence | MIT |
| Acquisition date | 2026-12-13 |
| Source URL | Not supplied in the archive; none invented |

The selected CSV is included under
`data/experimental/1n4004_forward/`. The original source archive is not
redistributed. The included CSV is retained as supplied; its SHA-256 hash is
recorded in the metadata for integrity verification. The CSV's structured metadata record is
[`metadata.json`](../data/experimental/1n4004_forward/metadata.json).
The metadata separately records the complete archive and CSV SHA-256 hashes,
the repository/archive attribution, the CC BY 4.0 measurement-data licence,
and the MIT licence for the original provider's measurement scripts.

The source archive includes an MIT licence for its measurement scripts and states that measurement data
and figures are CC BY 4.0. Attribution identifies
`diode-iv-measurements-main` by Spitzlsperger Technologies GmbH
(`blueberrye.io`) and names the CC BY 4.0 licence.

## Measurement methodology

The supplied `tools/ngu411_sweep.py` communicates with the NGU411 over raw
SCPI/TCP on port 5025. It resets the instrument, sets positive and negative
current compliance, enables or disables ammeter autoranging, turns the output
on, applies each set voltage, waits, and averages measured voltage and current
readings.

The README documents the forward sweep as 0 through approximately 0.815 V and
describes 5 mV steps. The script's defaults are 50 ms settle time and three
averaged readings. The README example uses 20 mA positive/negative compliance,
but no per-recording run log or instrument setting export was included.
Therefore:

- The 5 mV step and 0 to 0.815 V range are repository-documented.
- 50 ms settle time and three readings are script defaults, not proven
  actual-file settings.
- 20 mA compliance is a script example/default, not proven actual-file
  compliance.
- Ambient temperature, DUT temperature, uncertainty, instrument calibration,
  probe arrangement, and measurement uncertainty are not recorded.

The pilot does not assume missing values.

## Data inspection

The existing `import_experimental_csv` service was used. The file has the
original `v_set,v_meas,i_meas` header and 171 data records, rather than the
README's rounded 170-point table entry. It preserves source records and source
indices.

| Inspection item | Result |
| --- | --- |
| Data records, including invalid | 171 |
| Valid measured voltage/current pairs | 170 |
| Invalid first-row reading | Source index 1: `v_meas = nan`, `i_meas = nan` |
| Missing values | None beyond the invalid first reading |
| Measured-voltage range | -0.0002423983 V to 0.8146680333333333 V |
| Measured-current range | -15.95252 microampere to 50.03510666666667 mA |
| Exact duplicate data records | 0 |
| Duplicate measured-voltage values | 0 |
| Measured-voltage decreases | Source indices 3, 169, 170, 171 |
| Measured-current decreases | 20 source indices, including index 143 and the final point |
| High-current plateau threshold | Current >= 49 mA |
| High-current plateau records | Source indices 166-171 |

The invalid first reading is explicitly excluded from I-V plot pairs. It is not
silently removed from the imported raw dataset.

No exact duplicate records or repeated measured-voltage values were found.
Small measured-current variations at low current are consistent with the
repository's caveat that nanoampere readings are near the instrument floor.
The repository states that results below approximately 50 nA should be treated
as small rather than precise values.

The measured voltage is non-monotonic at source index 3 and again at indices
169-171 near the highest currents. Current has additional decreases in its
small-current noise region and at source index 143, where measured current
falls from approximately 7.69 mA to 4.21 mA before rising again. Source
indices 166-171 remain around 49-50 mA. This plateau is presented without
inferring compliance, thermal, instrument-range, or contact effects.

## Experimental I-V plot

The plot uses `v_meas`, not `v_set`, and excludes source index 1. Current is
displayed in mA for readability while the analysis retains amperes internally.

![1N4004 measured forward I-V curve](assets/1n4004_forward_iv.png)

The output plot is
[1n4004_forward_iv.png](assets/1n4004_forward_iv.png). It contains 170 plotted
valid pairs in source order and clearly represents the high-current plateau and
the 0.71 V current discontinuity for investigation.

## Shockley comparison eligibility

The existing Shockley diode domain model is not called with fitted parameters
in this pilot. The comparison is classified **EXPLORATORY** because:

- measurement temperature is missing;
- the archive does not provide documented saturation current or ideality
  factor for this CSV;
- measurement uncertainty is missing;
- the first reading is invalid;
- the source archive has no per-record run log of actual instrument settings;
- the 1N4004 is a real rectifier that may include series resistance, junction
  temperature effects, and instrument/compliance behavior absent from the ideal
  Shockley model.

No `Is` or ideality factor was fitted to the measured curve. No quantitative
Shockley residual curve is reported. A later comparison would require explicit
temperature and uncertainty metadata, a justified parameter source independent
of the test curve, and review of the regime in which the ideal model is
applicable.

## Scientific conclusions

The archive provides genuine measured 1N4004 forward sweeps with an explicit
instrument and documented CSV units. It is suitable for an experimental I-V
inspection and an exploratory discussion of real-device behavior.

It is not suitable for direct quantitative validation of the current ideal
Shockley implementation as supplied because temperature and independent model
parameters are absent. The high-current behavior, abrupt current changes, and
plateau should not be interpreted without measured run settings and
instrument/calibration context.

This pilot makes no claim of real-world defect detection, industrial
manufacturing readiness, or physical model validation.

## Recommended next step

If a later milestone proceeds, first seek from the repository owner or author:

1. the actual sweep settings used for `1n4004_forward.csv`;
2. ambient and junction-temperature data;
3. voltage/current uncertainty or instrument accuracy;
4. a stable repository publication URL and author attribution;
5. independent parameters or a clearly defined parameter-fitting protocol;
6. the intended source of the high-current plateau behavior.

The next milestone should not fit parameters or claim validation before those
items are resolved.



