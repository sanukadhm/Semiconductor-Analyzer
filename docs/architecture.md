# Architecture

The project separates scientific logic from presentation:

- `domain/` contains unit conventions and validated, UI-independent models.
- `services/` coordinates input loading and analysis without depending on
  widgets, including reproducible datasets generated from domain models.
- `ui/` contains the PySide6 presentation layer; diode and MOSFET simulators
  are separate pages within the main window.
- `tests/` mirrors the domain and service layers so scientific behavior can
  be tested without launching the desktop application.

All internal length values use meters. Other physical quantities should use
their corresponding SI units at module boundaries; conversions belong in the
domain layer, not in widgets.

Matplotlib is a base dependency because the desktop diode and MOSFET
simulators embed their plots. Both pages call domain-layer models for all
physics calculations; presentation code does not reproduce model equations.
The MOSFET page exports calculated curve values through Python's standard CSV
library. Optional dependency groups keep additional numerical-analysis and
machine-learning packages out of the base installation until needed.
Machine-learning packages do not imply that any physical model is validated.

The dataset-generation service is independent of both UI pages and delegates
all calculated currents to the diode and NMOS domain models. It emits
explicitly labelled synthetic data and exports CSV without adding a dataframe
dependency.

The dataset-inspection service is also UI-independent. It imports the
generation schema without changing source files, validates SI-valued fields
and model-derived results against the domain models, and provides per-device
statistics, correlations, filters, and NumPy arrays for future visualization.
It currently accepts only `SYNTHETIC` datasets; imported rows are never
relabelled as experimental data. See
[dataset_inspection.md](dataset_inspection.md) for its validation and analysis
contract.

The separate anomaly-detection service consumes validated inspection results,
prepares device-specific numerical features, and runs an Isolation Forest.
It also creates copied evaluation datasets with explicitly labelled
artificial outliers and computes evaluation metrics. It is not connected to
the UI and does not use or modify the domain physics models. See
[anomaly_detection.md](anomaly_detection.md) for feature selection, settings,
evaluation methodology, and limitations.

The anomaly-evaluation service provides reproducible holdout experiments,
contamination sweeps, feature ablations, and a transparent robust-z baseline.
Its scaler and Isolation Forest are fitted using clean training rows only;
injected evaluation labels are used only to calculate metrics.

The physics-consistency service recalculates expected device current through
the existing diode and NMOS domain models, reports stabilized residuals, and
compares a fixed residual-threshold detector with Isolation Forest and the
training-only robust-z baseline on shared holdout rows. It does not alter
domain equations or connect to the UI. See
[physics_consistency.md](physics_consistency.md) for tolerances, methodology,
results, and limitations.

The experimental-data service is an independent, read-only CSV import and
inspection pathway. It keeps raw source values and explicit provenance and
metadata separate from the synthetic schema. Delimiter, encoding, and
decimal separator are caller-configured rather than guessed. It reports
missing/invalid values and exact duplicate records without changing or
deduplicating source rows. Optional uncertainty and row-level condition
columns remain source data and are not assigned inferred meaning. I-V plot
data requires explicit column selection and returns source-order record
indices, units, and excluded-point indices. Guarded diode/NMOS comparisons
require documented roles, SI units, conditions, and model parameters, and are
not claims of model validation. See [experimental_data.md](experimental_data.md)
for supported formats, validation rules, and limitations.

The 1N4004 forward I-V pilot is a source-preserving use of this service:
the supplied archive and CSV are kept unchanged, the pilot imports only
`1n4004_forward.csv`, and all plotting/comparison eligibility is reported
through the UI-independent experimental pilot workflow. See
[1n4004_experimental_pilot.md](1n4004_experimental_pilot.md).

Experimental residual analysis is isolated in
`services.measurement_uncertainty`. It accepts explicit finite measured and
predicted currents, optional explicitly supplied measurement/model
uncertainties, and an explicit relative-current floor. It reports signed,
absolute, and stabilized relative residuals plus source indices and threshold
flags. It rejects synthetic provenance and never invents uncertainties or
physics parameters. See [measurement_uncertainty.md](measurement_uncertainty.md).

The `Experimental Data` PySide6 page provides import and inspection UI only.
It calls `services.experimental_data.import_experimental_csv()` and displays
the returned immutable rows, column inspections, provenance, quality counts,
and explicit column-mapping status. It does not parse CSVs itself, call
domain equations, plot measurements, or change source files. It may present
metadata from a neighbouring `metadata.json` file and otherwise labels source
provenance as unknown/unclassified. The 10.0A page is limited to import,
inspection, preview, classification, and column selection; visualization,
model comparison, and residual UI belong to later milestones.

The 10.0B extension adds separate Matplotlib I-V and residual canvases,
explicit model-input controls, source-order measurement markers, residual
summaries, and threshold flags. Plot data is delegated to
`services.experimental_data`; theoretical currents use the existing Shockley
and NMOS domain functions; residual calculations use
`services.measurement_uncertainty`. The UI does not fit parameters or infer
missing temperature, units, uncertainty, or defect status.

For 10.0C, the workflow boundary is additionally enforced in the UI:
dataset replacement, import failure, synthetic-data rejection, and column
selection changes clear stale plots and comparison/residual state. This
does not modify scientific calculations or source files. The residual
plot and summaries consume only `measurement_uncertainty.calculate_experimental_residuals()`;
its source-record indices and sign convention are passed directly. The UI
does not add a second residual formula or uncertainty implementation.

Milestone 10.1 separates reporting from UI and physics:

- `services.report_generation` creates a structured immutable report snapshot
  from imported data, I-V plot data, residual analysis, and comparison status.
- `services.report_export` exports CSV measurements/exclusions/residuals/
  model predictions and builds PDF reports with ReportLab Platypus.
- The Experimental Data page owns only dialogs and presentation state.

Reporting never recalculates semiconductor equations or fits parameters.
PDF and CSV exports preserve source indices and refuse to overwrite existing
output files by default. See [reporting.md](reporting.md).

## Milestone 10.2 application shell

The top-level window uses a PySide6 sidebar and hidden tab control. Each
navigation destination is one existing or new QWidget implementation:

- Dashboard
- Diode Simulation
- MOSFET Simulation
- Experimental Data
- Reports
- Settings

The hidden tab control preserves a compact page registry and existing
widget-level testability. The sidebar, header, status bar and theme styling
do not contain scientific calculations.

The settings page uses `QSettings` for the Light/Dark preference and exposes
application version/platform information. Theme changes update a centralized
Qt palette/stylesheet module.

The packaged application is configured through `semiconductor-analyzer.spec`
and `build_windows.ps1`. The build includes the source application, data and
documentation directories and ReportLab/Matplotlib hooks. Temporary build
and virtual environments are not source assets.

Performance is documented in [performance.md](performance.md). The in-memory
25,000-record service/import audit remains synchronous; no QThread worker is
required at the measured current size. Report and large-data operations should
be moved to workers if responsiveness degrades on supported hardware.
