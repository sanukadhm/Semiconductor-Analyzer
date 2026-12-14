# Semiconductor Analyzer

Semiconductor Analyzer is a lightweight Windows desktop engineering application
for Shockley diode simulation, ideal long-channel NMOS simulation,
experimental CSV inspection, theoretical comparison, residual analysis, and
traceable PDF/CSV reporting.

![Dashboard](docs/assets/screenshots/dashboard.png)

## Main capabilities

- Diode and NMOS simulation using existing UI-independent domain models
- Sidebar-based Dashboard, Simulation, Experimental Data, Reports, and Settings pages
- Light and persistent dark themes
- Read-only experimental CSV import and preview
- Explicit column and unit mapping
- Source-record-index traceability
- Experimental I-V and residual plots
- Guarded Shockley/NMOS comparisons
- Structured PDF reports and valid/excluded/residual/prediction CSV exports

## Screenshots

![Diode](docs/assets/screenshots/diode.png)

![MOSFET](docs/assets/screenshots/mosfet.png)

![Experimental Data](docs/assets/screenshots/experimental.png)

![Reports](docs/assets/screenshots/reports.png)

![Dark Settings](docs/assets/screenshots/settings-dark.png)

![1N4004 report sample](docs/assets/1n4004_experimental_report.pdf)

## Installation

Requirements:

- Windows
- Python 3.11 or newer

Development installation:

```powershell
cd .\Semiconductor-Analyzer
python -m pip install -e ".[dev]"
```

Optional ML and numerical dependencies:

```powershell
python -m pip install -e ".[analysis,ml]"
```

## Launch

Installed console entry point:

```powershell
semiconductor-analyzer
```

Or launch from the source tree:

```powershell
python -m semiconductor_analyzer.app
```

## Experimental workflow

1. Open **Experimental Data**.
2. Import a CSV and configure delimiter, encoding and decimal convention.
3. Review quality counts and missing/invalid values.
4. Explicitly select voltage and current columns.
5. Plot measured I-V values.
6. Supply model parameters only from documented independent sources.
7. Review comparison eligibility and residuals.
8. Generate a report or export CSV/PDF results.

The source CSV is never modified. Unknown units, temperatures, parameters and
uncertainties remain explicitly unavailable.

## Scientific limitations

- The Shockley model is an ideal junction relation.
- The NMOS model is an ideal long-channel square-law model.
- Exploratory comparisons are not experimental validation.
- Residual threshold flags are not confirmed semiconductor defects.
- The application does not fit physical parameters or infer uncertainty.
- Synthetic datasets are separate from experimental datasets.
- The 1N4004 pilot is exploratory and has missing temperature, independent
  model parameters and measurement uncertainty.

## Testing

```powershell
python -m pytest
python -m pytest tests\services\test_report_export.py -q
python -m pytest tests\ui\test_main_window.py -q
```

## Windows executable build

Install build dependencies and run the reproducible PyInstaller script:

```powershell
python -m pip install -e ".[dev,build]"
.\build_windows.ps1
```

Or run PyInstaller directly:

```powershell
python -m PyInstaller --noconfirm --clean semiconductor-analyzer.spec
```

The distribution is created at:

```text
dist\SemiconductorAnalyzer\SemiconductorAnalyzer.exe
```

The executable was built and launched successfully offscreen in the current
Windows environment. A final graphical launch should still be performed on
the target Windows computer.

## Documentation

- [Architecture](docs/architecture.md)
- [Physics assumptions](docs/physics.md)
- [Experimental data](docs/experimental_data.md)
- [Measurement uncertainty](docs/measurement_uncertainty.md)
- [Reporting and export](docs/reporting.md)
- [Performance and validation](docs/performance.md)

## Project structure

```text
src/
  semiconductor_analyzer/
    domain/
    services/
    ui/
tests/
data/
docs/
```

