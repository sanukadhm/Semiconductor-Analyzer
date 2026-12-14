# Experimental analysis reporting and export

The reporting system is part of the Experimental Data desktop tab. It uses
service-level report generation and export modules; Qt widgets do not
recalculate model currents or residuals.

## Generate a report

1. Import an experimental CSV.
2. Select voltage and current columns explicitly.
3. Optionally plot the I-V data.
4. Optionally calculate a guarded diode/NMOS comparison and residual analysis.
5. Select **Generate Report**.
6. Use **Export PDF** or one of the CSV export buttons.

The report is a snapshot of currently available data and analysis. Re-importing
a dataset or changing columns clears stale report/plot state.

## Report contents

A report includes:

- cover identity and report generation time;
- executive summary;
- dataset identity and provenance;
- available measurement conditions;
- data-quality counts and source-record indices;
- experimental I-V graph when valid paired points exist;
- theoretical comparison status and explicit parameters;
- residual convention and available statistics;
- scientific limitations and reproducibility configuration.

Unknown or unavailable values are stated explicitly. The report does not infer
temperature, units, physical parameters, uncertainty, or provenance.

## Comparison status

- **Not eligible**: required units, mappings, parameters, conditions, or
  provenance are unavailable.
- **Eligible for exploratory comparison**: explicit assumptions permit a
  calculation, but the result is not experimental validation.
- **Comparison calculated**: a finite prediction was calculated.
- **Experimentally validated**: never assigned automatically.

## Residual interpretation

Residual convention:

`I_residual = I_measured - I_predicted`

Residual summaries and threshold flags describe deviation from the selected
model. They do not establish semiconductor defects or industrial readiness.
Missing uncertainty remains missing. Independent uncertainty propagation is
only performed when explicitly justified.

## CSV exports

- Valid measurements export finite paired voltage/current values.
- Excluded records export raw source values and exclusion reasons.
- Residual export preserves source-record indices and threshold flags.
- Model prediction export labels calculated values separately from measured
  values.

Exports refuse to overwrite existing files by default. No export modifies the
original imported CSV.

## Software limits

PDF/CSV export is not experimental validation. A report only describes the
available imported data, configured units, supplied parameters, and calculated
software results. The 1N4004 pilot PDF is an [example](assets/1n4004_experimental_report.pdf)
showing the report format and explicitly unavailable comparison.
