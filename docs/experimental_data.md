# Experimental data inspection

`services.experimental_data` is a read-only, UI-independent pathway for
inspecting external CSV measurements. It is separate from
`services.dataset_generation` and `services.dataset_inspection`: those
services create and validate the application's canonical `SYNTHETIC` schema.
Experimental imports retain the source cell text and are never relabelled or
converted to synthetic data.

## Import and metadata

Call `import_experimental_csv(path, metadata)` with an
`ExperimentalDatasetMetadata`. The metadata records the dataset name,
provenance status, source/URL, DOI, license, device and material, device-ID
column, measurement variables, units, conditions, explicit column roles,
model parameters, limitations, and additional scalar fields. Unknown facts
should be left unset or recorded as unknown; the importer does not infer a
device type, column meaning, units, or physical conditions from names or
values.

The importer reads comma-delimited, UTF-8 (BOM-aware) CSV by default and does
not write to the original file. Delimiter, text encoding, and decimal
separator can be supplied explicitly to `import_experimental_csv()`. It
supports one-character delimiters, registered Python text codecs, and either
period or comma decimal marks. It does not guess file formats, encodings, or
decimal conventions, and does not interpret thousands separators. For
example, semicolon-delimited data with comma decimals must be configured with
`delimiter=";"` and `decimal_separator=","`.

Raw decoded cell strings remain available in immutable row mappings, and the
selected delimiter, encoding, decimal mark, source path, and original
metadata are retained on the dataset. Empty cells and `NA`, `N/A`, `NULL`,
and `NONE` are counted as missing. Non-finite numeric tokens and non-numeric
entries in explicitly mapped or otherwise numeric/mixed columns are reported
as invalid. Missing and invalid counts are separate. Columns are identified
as numeric, text, mixed, or empty; numeric summaries include count, mean,
population standard deviation, minimum, maximum, and median.

Short rows are padded as missing with a warning; rows with too many fields,
malformed quoting, duplicate headers (also after trimming surrounding
whitespace), empty headers, or no records are rejected. Completely blank
records are retained as rows with missing cells. Exact duplicate raw records
are reported by 1-based data-record indices and retained; the service does
not collapse them or infer duplicates from approximate numeric equality.
It does not classify equal voltage/current readings as duplicates when other
record fields differ (for example, device ID or sweep direction).
The exact `SYNTHETIC` value in a `dataset_label` column and the synthetic
provenance status are rejected by this pathway.

The importer retains all raw rows and inspection results in memory. A
25,000-record regression test checks ordinary large-file handling, but the
service is not a streaming parser and has no supported maximum file size;
files must fit available memory. Select an explicit encoding when a source
is not UTF-8. Decoding is strict rather than lossy.

Optional uncertainty columns, such as voltage uncertainty in volts or
current uncertainty in amperes, are imported and summarized like other
explicitly named numeric columns. Describe them in `measurement_variables`
and provide their units in `units` when available. They are never invented or
defaulted when absent, and the service does not propagate uncertainties,
derive error bars, or use them for weighted fitting.

Global facts such as temperature or measurement configuration can be
recorded in `measurement_conditions`; row-varying device identifiers,
sweep directions, and configurations remain ordinary source columns. The
`device_id_column`, device material, and other metadata are explicit and
optional. Missing conditions are not filled with defaults.

## Visualization and model comparison

`prepare_iv_plot_data()` takes explicit voltage and current column names and
returns paired numeric values plus their declared source units. It does not
convert units and preserves source order. The returned 1-based
`record_indices` and `excluded_record_indices` map plotted and omitted points
to imported records; `omitted_record_count` reports the number omitted.
Missing and invalid axis values are omitted rather than converted to zero.
An explicitly selected mixed column is usable when at least some numeric
values were identified; invalid/non-numeric records are excluded and
traceable. An empty plot result is returned with all excluded indices when no
complete pairs remain. A plotting caller must label axes with the returned
units and handle the possibility of no plotted points.

`assess_model_comparison()` reports `COMPARABLE`, `EXPLORATORY`, or
`INCOMPATIBLE`. Comparison requires explicit column-role mappings, exact SI
unit metadata, complete finite measurements, the necessary model parameters
and conditions, a matching device type, and recorded, non-`UNVERIFIED`
provenance. `compare_with_model()` then calls the existing Shockley diode or
ideal long-channel NMOS function and returns measured currents, predicted
currents, and residuals. The NMOS pathway also records temperature as
measurement context, although the current NMOS equation has no temperature
input.

`COMPARABLE` means only that the supplied documented inputs are sufficient
for a numerical comparison to the existing equation. It is not a finding that
the device satisfies that equation, nor evidence of experimental validation.
The provenance status is supplied metadata and is not independently
authenticated by the importer; a recorded source string or URL is not source
verification.
In particular, the comparison gate cannot establish that a device is an
ideal silicon PN junction or a long-channel enhancement NMOS. Schottky,
heterojunction, 2D-material, nonideal, or otherwise out-of-domain devices may
be scientifically incompatible even when their columns and units are
complete. Review the device physics, publication, conditions, and model
assumptions before interpreting residuals.

This service does not download data, alter physics models, import data into
the desktop UI, run machine learning, or modify the synthetic workflow. It
adds no dependencies beyond Python and NumPy.

## Desktop I-V visualization and comparison

The **Experimental Data** page uses `prepare_iv_plot_data()` after the user
explicitly selects voltage and current columns. It plots only paired finite
numeric values in source order. Source indices for excluded values are
reported, and the plot uses markers rather than joining possible unrelated
points across missing or invalid records. Axis labels use verified source
units; an unknown unit is displayed explicitly as "unit not specified".
Current in amperes is displayed in mA for readability, without changing the
stored SI value.

Theoretical comparisons are separate and require explicit inputs. A diode
comparison requires positive finite saturation current, ideality factor,
absolute temperature, voltage in V, and current in A. An NMOS comparison
requires explicit VGS and VDS columns plus threshold voltage, electron
mobility, oxide capacitance per area, channel width, channel length,
temperature context, and V/A units. The page calls the existing Shockley or
NMOS domain functions through the experimental comparison and residual
services; it has no fitting or parameter-estimation logic.

Comparison status meanings are:

- **Not eligible:** required units, mappings, model inputs, or device identity
  are missing or incompatible.
- **Eligible for exploratory comparison:** documented assumptions are
  sufficient to calculate a comparison, but provenance or missing/invalid
  source records prevent treating it as complete model validation.
- **Comparison calculated:** a finite theoretical curve was calculated for
  the selected complete/valid points.
- **Experimentally validated:** not assigned automatically by this page.

Residual values are calculated through
`services.measurement_uncertainty.calculate_experimental_residuals()`. The
page shows signed residual, absolute residual, stabilized relative residual,
current floor, summaries, excluded source indices, uncertainty status, and
threshold flags. It provides a residual plot against source-record index.
Missing uncertainty is reported as missing, never inferred from README
noise caveats or instrument specifications.

For the 1N4004 pilot, the interface does not claim a validated Shockley
comparison. It reports the invalid first record, missing temperature,
missing independent model parameters, missing uncertainty, and no fitted
values. A real Shockley calculation would require explicit documented
parameters and temperature outside this pilot metadata.

## Milestone 10.0C integration audit

The desktop workflow has been reviewed end-to-end. A successful import leaves
the source CSV unchanged and preserves raw values, source-record indices,
column definitions, units, and sidecar provenance. The I-V plot uses the
explicitly selected voltage and current columns and preserves source order.
It uses Matplotlib markers only, so missing or invalid records are not joined
into fabricated continuous measurements. Valid points are those where both
selected axis values are finite; excluded source indices are displayed.

Unit handling is explicit:

- SI comparison requires voltage units of `V` and current units of `A`.
- The I-V plot may display current in mA for readability only when the source
  unit is exactly `A`; internal plot and residual values remain in amperes.
- Unknown source units are displayed as "unit not specified" and block
  theoretical comparison. The application does not convert mV, uA, or other
  units unless a verified source unit and explicit conversion are supplied.

The residual convention is
\[
I_{\mathrm{residual}}=I_{\mathrm{measured}}-I_{\mathrm{predicted}}.
\]
For diode and NMOS comparisons, measured and predicted currents are paired
to the same finite voltage/operating-point inputs and aligned by original
1-based source-record indices. The relative residual uses the configured
positive current floor. Missing and invalid predicted/measured values remain
excluded and identified.

Theoretical comparison status is separate from validation:

- `Not eligible` means required mappings, units, parameters, conditions,
  provenance, or device identity is missing or incompatible.
- `Eligible for exploratory comparison` means explicitly supplied inputs can
  produce a finite calculation, but it is not model validation.
- `Comparison calculated` means the UI requested and received a finite
  calculation; it does not prove experimental validity.
- `Experimentally validated` is never assigned automatically.

Dataset replacement, failed imports, synthetic-label rejection, and column
selection changes clear stale I-V plots, residual plots, residual summaries,
and model eligibility state. Physical parameter fields are reset on a new
dataset import so assumptions cannot silently carry across datasets.
Failed imports retain a clear error and leave no preview or stale plot.

The UI audit does not demonstrate physical model validation. Passing UI tests
only verifies software integration and deterministic test behavior. Real
measurement validity requires independently documented units, conditions,
parameters, uncertainty, and source provenance.
