# Dataset inspection and analysis

`services.dataset_inspection.import_dataset_csv(path)` reads a generated CSV
without changing the original file. The service is independent of the desktop
UI and uses the schema from `services.dataset_generation`; it adds no
dependencies beyond the existing Python and NumPy requirements.

## Validation and provenance

The importer requires every column in the generator's schema. It validates
numeric and integer fields, rejects non-finite values, checks required values
and device-specific fields, and enforces the SI units represented by the
canonical column names. It does not convert values from alternative units.
The device type, physics-model identifier, operating region, and model outputs
are checked for consistency. Current, NMOS beta, and NMOS operating regions
are recalculated with the domain models; rows that do not agree are rejected.

Only rows labelled `SYNTHETIC` are accepted. Experimental and other labels are
not imported or relabelled. The resulting `DatasetInspection` retains the
resolved source path and synthetic provenance, plus immutable row mappings.
Unknown extra columns are retained as text, but are not parsed or included in
analysis.

Missing required values, malformed numeric values, duplicate column names,
and inconsistent or invalid metadata raise `DatasetValidationError` with
actionable validation issues. Duplicate data rows are reported as warnings
with their CSV line numbers and remain included in results; sample index and
random seed are ignored when identifying otherwise identical rows.

## Analysis outputs

`DatasetInspection` groups numerical summaries by device type, so diode and
NMOS quantities are not pooled. Each numerical column, including numeric metadata such as sample index and
random seed, has count, mean, population standard deviation, minimum, maximum,
and median. Parameter summaries omit those metadata columns and `current_A`;
separate current summaries are provided.

Pearson correlations are calculated independently for each device type using
numeric model inputs and calculated current. Constant or incomplete features
are omitted, as are sample indexes and seeds. `filter_rows()` supports device
type and NMOS operating region. `numeric_arrays()` returns aligned NumPy
arrays for selected rows, suitable for downstream visualization; it raises a
clear error when filters match no rows.

The analyses describe the supplied synthetic model outputs and configured
sampling ranges. They are not experimental statistics, calibrated
device-population distributions, or evidence that the underlying physical
models apply outside their documented assumptions.
