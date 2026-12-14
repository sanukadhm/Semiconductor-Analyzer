"""Experimental CSV import and inspection page."""

import csv
import json
import math
from pathlib import Path
from dataclasses import replace

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PySide6.QtCore import Qt
from PySide6.QtGui import QDoubleValidator
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSplitter,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
    QFileDialog,
    QLineEdit,
)

from semiconductor_analyzer.domain.models.diode import shockley_diode_current
from semiconductor_analyzer.domain.models.mosfet import nmos_drain_current
from semiconductor_analyzer.services.experimental_data import (
    ColumnKind,
    ExperimentalDataError,
    ExperimentalDataset,
    ExperimentalDatasetMetadata,
    ProvenanceStatus,
    assess_model_comparison,
    compare_with_model,
    import_experimental_csv,
    prepare_iv_plot_data,
)
from semiconductor_analyzer.services.measurement_uncertainty import (
    ResidualConfig,
    ResidualAnalysis,
    calculate_experimental_residuals,
)
from semiconductor_analyzer.services.report_generation import (
    ExperimentalAnalysisReport,
    generate_experimental_report,
)
from semiconductor_analyzer.services.report_export import (
    export_excluded_records_csv,
    export_experimental_report_pdf,
    export_model_predictions_csv,
    export_residual_csv,
    export_valid_measurements_csv,
)


PREVIEW_LIMIT = 500


class ExperimentalDataPage(QWidget):
    """Import and inspect experimental CSVs without modifying source files."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._dataset: ExperimentalDataset | None = None
        self._classification = "Unknown/unclassified"
        self._iv_plot = None
        self._residual_analysis: ResidualAnalysis | None = None
        self._model_comparison_status = "Not eligible"
        self._model_name: str | None = None
        self._model_parameters: dict[str, float | str] = {}
        self._predicted_source_indices: tuple[int, ...] = ()
        self._predicted_values_a: tuple[float, ...] = ()
        self._current_residual_floor_a: float | None = None
        self._report: ExperimentalAnalysisReport | None = None

        title = QLabel("Experimental Data Analysis")
        title.setObjectName("experimental_data_title")
        title.setStyleSheet("font-size: 18px; font-weight: 600;")
        description = QLabel(
            "Import a CSV for read-only inspection. This page does not verify "
            "dataset provenance or convert experimental measurements to synthetic data."
        )
        description.setObjectName("experimental_data_description")
        description.setWordWrap(True)

        self.import_button = QPushButton("Import CSV")
        self.import_button.setObjectName("experimental_import_button")
        self.import_button.clicked.connect(self.choose_csv)

        self.file_label = QLabel("No file selected")
        self.file_label.setObjectName("experimental_file_label")
        self.file_label.setWordWrap(True)

        self.delimiter_combo = QComboBox()
        self.delimiter_combo.setObjectName("experimental_delimiter_combo")
        self.delimiter_combo.addItem("Comma (,)", ",")
        self.delimiter_combo.addItem("Semicolon (;)", ";")
        self.delimiter_combo.addItem("Tab", "\t")
        self.delimiter_combo.addItem("Pipe (|)", "|")

        self.encoding_combo = QComboBox()
        self.encoding_combo.setObjectName("experimental_encoding_combo")
        self.encoding_combo.addItem("UTF-8 / BOM", "utf-8-sig")
        self.encoding_combo.addItem("UTF-8", "utf-8")
        self.encoding_combo.addItem("Windows-1252", "cp1252")

        self.decimal_combo = QComboBox()
        self.decimal_combo.setObjectName("experimental_decimal_combo")
        self.decimal_combo.addItem("Period (.)", ".")
        self.decimal_combo.addItem("Comma (,)", ",")

        controls = QGroupBox("Import configuration")
        controls_layout = QFormLayout(controls)
        controls_layout.addRow("Delimiter", self.delimiter_combo)
        controls_layout.addRow("Text encoding", self.encoding_combo)
        controls_layout.addRow("Decimal convention", self.decimal_combo)

        left_layout = QVBoxLayout()
        left_layout.addWidget(self.import_button)
        left_layout.addWidget(self.file_label)
        left_layout.addWidget(controls)

        self.classification_label = QLabel("Classification: Unknown/unclassified")
        self.classification_label.setObjectName("experimental_classification")
        self.classification_label.setStyleSheet(
            "background: #EEF2F6; border: 1px solid #CBD5E1; "
            "border-radius: 4px; padding: 8px;"
        )
        self.classification_label.setWordWrap(True)

        self.dataset_info_label = QLabel("Dataset information: not imported")
        self.dataset_info_label.setObjectName("experimental_dataset_info")
        self.dataset_info_label.setWordWrap(True)

        self.columns_label = QLabel("Available columns: none")
        self.columns_label.setObjectName("experimental_columns")
        self.columns_label.setWordWrap(True)

        self.provenance_label = QLabel("Provenance: unknown")
        self.provenance_label.setObjectName("experimental_provenance")
        self.provenance_label.setWordWrap(True)

        left_layout.addWidget(self.classification_label)
        left_layout.addWidget(self.dataset_info_label)
        left_layout.addWidget(self.columns_label)
        left_layout.addWidget(self.provenance_label)

        model_group = QGroupBox("Theoretical model comparison")
        model_layout = QFormLayout(model_group)
        self.model_combo = QComboBox()
        self.model_combo.setObjectName("experimental_model_combo")
        self.model_combo.addItem("Not selected", None)
        self.model_combo.addItem("Diode (Shockley)", "diode")
        self.model_combo.addItem("NMOS (square-law)", "nmos")
        self.model_combo.currentTextChanged.connect(
            lambda _text: self._clear_analysis_results()
        )
        model_layout.addRow("Model", self.model_combo)

        self.saturation_current_input = QLineEdit()
        self.saturation_current_input.setObjectName("experimental_saturation_current")
        self.saturation_current_input.setPlaceholderText("Saturation current in A")
        self.ideality_factor_input = QLineEdit()
        self.ideality_factor_input.setObjectName("experimental_ideality_factor")
        self.ideality_factor_input.setPlaceholderText("Positive dimensionless value")
        self.temperature_input = QLineEdit()
        self.temperature_input.setObjectName("experimental_temperature")
        self.temperature_input.setPlaceholderText("Absolute temperature in K")
        for field in (
            self.saturation_current_input,
            self.ideality_factor_input,
            self.temperature_input,
        ):
            field.setValidator(QDoubleValidator(field))
            field.validator().setNotation(
                QDoubleValidator.Notation.ScientificNotation
            )
        model_layout.addRow("Diode Is (A)", self.saturation_current_input)
        model_layout.addRow("Diode n", self.ideality_factor_input)
        model_layout.addRow("Temperature (K)", self.temperature_input)

        self.nmos_gate_column_combo = QComboBox()
        self.nmos_gate_column_combo.setObjectName("experimental_nmos_gate_column")
        self.nmos_gate_column_combo.addItem("Not selected", None)
        self.nmos_drain_column_combo = QComboBox()
        self.nmos_drain_column_combo.setObjectName("experimental_nmos_drain_column")
        self.nmos_drain_column_combo.addItem("Not selected", None)
        self.nmos_gate_column_combo.currentTextChanged.connect(
            self._clear_analysis_results
        )
        self.nmos_drain_column_combo.currentTextChanged.connect(
            self._clear_analysis_results
        )
        model_layout.addRow("NMOS VGS column", self.nmos_gate_column_combo)
        model_layout.addRow("NMOS VDS column", self.nmos_drain_column_combo)

        self.threshold_voltage_input = QLineEdit()
        self.mobility_input = QLineEdit()
        self.oxide_input = QLineEdit()
        self.width_input = QLineEdit()
        self.length_input = QLineEdit()
        for field in (
            self.threshold_voltage_input,
            self.mobility_input,
            self.oxide_input,
            self.width_input,
            self.length_input,
        ):
            field.setValidator(QDoubleValidator(field))
            field.validator().setNotation(
                QDoubleValidator.Notation.ScientificNotation
            )
        self.threshold_voltage_input.setPlaceholderText("V")
        self.mobility_input.setPlaceholderText("m^2/(V s)")
        self.oxide_input.setPlaceholderText("F/m^2")
        self.width_input.setPlaceholderText("m")
        self.length_input.setPlaceholderText("m")
        model_layout.addRow("NMOS Vth (V)", self.threshold_voltage_input)
        model_layout.addRow("NMOS mobility", self.mobility_input)
        model_layout.addRow("NMOS Cox", self.oxide_input)
        model_layout.addRow("NMOS width (m)", self.width_input)
        model_layout.addRow("NMOS length (m)", self.length_input)

        self.current_floor_input = QLineEdit("1e-12")
        self.current_floor_input.setObjectName("experimental_residual_floor")
        self.absolute_threshold_input = QLineEdit()
        self.absolute_threshold_input.setObjectName(
            "experimental_absolute_residual_threshold"
        )
        self.absolute_threshold_input.setPlaceholderText("Optional A threshold")
        self.sigma_threshold_input = QLineEdit()
        self.sigma_threshold_input.setObjectName(
            "experimental_uncertainty_sigma_threshold"
        )
        self.sigma_threshold_input.setPlaceholderText("Optional sigma multiplier")
        for field in (
            self.current_floor_input,
            self.absolute_threshold_input,
            self.sigma_threshold_input,
        ):
            field.setValidator(QDoubleValidator(field))
            field.validator().setNotation(
                QDoubleValidator.Notation.ScientificNotation
            )
        model_layout.addRow("Relative floor (A)", self.current_floor_input)
        model_layout.addRow("Absolute threshold (A)", self.absolute_threshold_input)
        model_layout.addRow("Uncertainty threshold", self.sigma_threshold_input)

        self.compare_button = QPushButton("Calculate comparison")
        self.compare_button.setObjectName("experimental_compare_button")
        self.compare_button.clicked.connect(self.calculate_comparison)
        model_layout.addRow(self.compare_button)

        self.model_status_label = QLabel("Comparison eligibility: Not eligible")
        self.model_status_label.setObjectName("experimental_model_status")
        self.model_status_label.setWordWrap(True)
        model_layout.addRow(self.model_status_label)
        left_layout.addWidget(model_group)
        left_layout.addStretch()
        left_panel = QWidget()
        left_panel.setLayout(left_layout)
        left_panel.setMinimumWidth(260)
        left_panel.setMaximumWidth(390)

        self.summary_label = QLabel("No dataset imported")
        self.summary_label.setObjectName("experimental_summary")
        self.summary_label.setWordWrap(True)

        mapping_group = QGroupBox("Explicit I-V column mapping")
        mapping_layout = QFormLayout(mapping_group)
        self.voltage_column_combo = QComboBox()
        self.voltage_column_combo.setObjectName("experimental_voltage_column")
        self.voltage_column_combo.currentTextChanged.connect(
            self._on_column_selection_changed
        )
        self.current_column_combo = QComboBox()
        self.current_column_combo.setObjectName("experimental_current_column")
        self.current_column_combo.currentTextChanged.connect(
            self._on_column_selection_changed
        )
        mapping_layout.addRow("Voltage column", self.voltage_column_combo)
        mapping_layout.addRow("Current column", self.current_column_combo)

        self.mapping_status_label = QLabel(
            "Select a voltage and current column after import."
        )
        self.mapping_status_label.setObjectName("experimental_mapping_status")
        self.mapping_status_label.setWordWrap(True)

        self.table = QTableWidget()
        self.table.setObjectName("experimental_preview_table")
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)

        self.plot_button = QPushButton("Plot selected I-V columns")
        self.plot_button.setObjectName("experimental_plot_button")
        self.plot_button.clicked.connect(self.plot_experimental_iv)

        self.quality_label = QLabel(
            "Data quality: import a CSV and select voltage/current columns."
        )
        self.quality_label.setObjectName("experimental_quality")
        self.quality_label.setWordWrap(True)

        self.residual_summary_label = QLabel(
            "Residuals: no comparison calculated."
        )
        self.residual_summary_label.setObjectName(
            "experimental_residual_summary"
        )
        self.residual_summary_label.setWordWrap(True)

        self.iv_figure = Figure()
        self.iv_axes = self.iv_figure.add_subplot(111)
        self.iv_canvas = FigureCanvasQTAgg(self.iv_figure)
        self.iv_canvas.setMinimumHeight(260)

        self.residual_figure = Figure()
        self.residual_axes = self.residual_figure.add_subplot(111)
        self.residual_canvas = FigureCanvasQTAgg(self.residual_figure)
        self.residual_canvas.setMinimumHeight(260)

        analysis_tabs = QTabWidget()
        analysis_tabs.setObjectName("experimental_analysis_tabs")
        iv_tab = QWidget()
        iv_layout = QVBoxLayout(iv_tab)
        iv_layout.addWidget(self.quality_label)
        iv_layout.addWidget(self.plot_button)
        iv_layout.addWidget(self.iv_canvas, stretch=1)
        analysis_tabs.addTab(iv_tab, "Experimental I-V")
        residual_tab = QWidget()
        residual_layout = QVBoxLayout(residual_tab)
        residual_layout.addWidget(self.residual_summary_label)
        residual_layout.addWidget(self.residual_canvas, stretch=1)
        analysis_tabs.addTab(residual_tab, "Residual analysis")

        reporting_group = QGroupBox("Report and export")
        reporting_layout = QHBoxLayout(reporting_group)
        self.generate_report_button = QPushButton("Generate Report")
        self.generate_report_button.setObjectName("experimental_generate_report")
        self.generate_report_button.clicked.connect(self.generate_report)
        self.export_pdf_button = QPushButton("Export PDF")
        self.export_pdf_button.setObjectName("experimental_export_pdf")
        self.export_pdf_button.clicked.connect(self.export_pdf)
        self.export_valid_csv_button = QPushButton("Export Valid CSV")
        self.export_valid_csv_button.setObjectName("experimental_export_valid_csv")
        self.export_valid_csv_button.clicked.connect(self.export_valid_csv)
        self.export_excluded_csv_button = QPushButton("Export Excluded CSV")
        self.export_excluded_csv_button.setObjectName("experimental_export_excluded_csv")
        self.export_excluded_csv_button.clicked.connect(self.export_excluded_csv)
        self.export_residual_csv_button = QPushButton("Export Residual CSV")
        self.export_residual_csv_button.setObjectName("experimental_export_residual_csv")
        self.export_residual_csv_button.clicked.connect(self.export_residual_csv)
        self.export_prediction_csv_button = QPushButton("Export Predictions CSV")
        self.export_prediction_csv_button.setObjectName(
            "experimental_export_prediction_csv"
        )
        self.export_prediction_csv_button.clicked.connect(
            self.export_prediction_csv
        )
        for button in (
            self.generate_report_button,
            self.export_pdf_button,
            self.export_valid_csv_button,
            self.export_excluded_csv_button,
            self.export_residual_csv_button,
            self.export_prediction_csv_button,
        ):
            reporting_layout.addWidget(button)
        reporting_layout.addStretch()

        self.report_status_label = QLabel(
            "Report: not generated"
        )
        self.report_status_label.setObjectName("experimental_report_status")
        self.report_status_label.setWordWrap(True)

        main_layout = QVBoxLayout()
        main_layout.addWidget(self.summary_label)
        main_layout.addWidget(mapping_group)
        main_layout.addWidget(self.mapping_status_label)
        main_layout.addWidget(self.table, stretch=1)
        main_layout.addWidget(analysis_tabs, stretch=1)
        main_layout.addWidget(reporting_group)
        main_layout.addWidget(self.report_status_label)

        main_panel = QWidget()
        main_panel.setLayout(main_layout)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(left_panel)
        splitter.addWidget(main_panel)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)

        self.status_label = QLabel("Ready")
        self.status_label.setObjectName("experimental_status")
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet("color: #475569;")

        self.warning_label = QLabel(
            "No comparison or model validation is performed on this page."
        )
        self.warning_label.setObjectName("experimental_warning")
        self.warning_label.setWordWrap(True)
        self.warning_label.setStyleSheet("color: #92400e;")

        layout = QVBoxLayout(self)
        layout.addWidget(title)
        layout.addWidget(description)
        layout.addWidget(splitter, stretch=1)
        layout.addWidget(self.status_label)
        layout.addWidget(self.warning_label)

    def generate_report(self) -> ExperimentalAnalysisReport | None:
        if self._dataset is None:
            self.report_status_label.setText(
                "Report unavailable: import an experimental dataset first."
            )
            return None
        voltage = self.voltage_column_combo.currentData()
        current = self.current_column_combo.currentData()
        voltage_name = str(voltage) if voltage else None
        current_name = str(current) if current else None
        try:
            report = generate_experimental_report(
                self._dataset,
                voltage_column=voltage_name,
                current_column=current_name,
                iv_plot=self._iv_plot,
                residual=self._residual_analysis,
                comparison_status=self._model_comparison_status,
                model=self._model_name,
                model_parameters=self._model_parameters,
                predicted_source_indices=self._predicted_source_indices,
                predicted_values_a=self._predicted_values_a,
                relative_residual_floor_a=self._current_residual_floor_a,
                import_configuration={
                    "Import delimiter": self.delimiter_combo.currentData(),
                    "Import encoding": self.encoding_combo.currentData(),
                    "Import decimal separator": self.decimal_combo.currentData(),
                },
            )
        except (TypeError, ValueError, OSError) as exc:
            self.report_status_label.setText(
                f"Report unavailable: {exc}"
            )
            return None
        self._report = report
        valid = report.quality.valid_plotted_records
        excluded = report.quality.excluded_records
        self.report_status_label.setText(
            f"Report ready: {report.identity.dataset_name}; "
            f"{valid} valid plotted records, {excluded} excluded records; "
            f"comparison: {report.comparison.status}."
        )
        return report

    def _save_output_path(self, title: str, file_filter: str) -> Path | None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            title,
            "",
            file_filter,
        )
        if not path:
            return None
        return Path(path)

    def export_pdf(self) -> Path | None:
        if self._report is None:
            self.generate_report()
        if self._report is None:
            return None
        output = self._save_output_path(
            "Export Experimental Analysis PDF",
            "PDF files (*.pdf)",
        )
        if output is None:
            return None
        try:
            result = export_experimental_report_pdf(
                self._report, output, overwrite=False
            )
        except (FileExistsError, OSError, ValueError) as exc:
            self.report_status_label.setText(
                f"PDF export failed: {exc}"
            )
            return None
        self.report_status_label.setText(
            f"PDF report exported: {result}"
        )
        return result

    def export_valid_csv(self) -> Path | None:
        if self._dataset is None:
            self.report_status_label.setText(
                "Valid-record export unavailable: no dataset imported."
            )
            return None
        voltage = self.voltage_column_combo.currentData()
        current = self.current_column_combo.currentData()
        if not voltage or not current:
            self.report_status_label.setText(
                "Valid-record export unavailable: select voltage and current columns."
            )
            return None
        output = self._save_output_path(
            "Export Valid Experimental Records",
            "CSV files (*.csv)",
        )
        if output is None:
            return None
        try:
            result = export_valid_measurements_csv(
                self._dataset,
                str(voltage),
                str(current),
                output,
            )
        except (FileExistsError, OSError, ValueError) as exc:
            self.report_status_label.setText(
                f"Valid-record export failed: {exc}"
            )
            return None
        self.report_status_label.setText(
            f"Valid-record CSV exported: {result}"
        )
        return result

    def export_excluded_csv(self) -> Path | None:
        if self._dataset is None:
            self.report_status_label.setText(
                "Excluded-record export unavailable: no dataset imported."
            )
            return None
        voltage = self.voltage_column_combo.currentData()
        current = self.current_column_combo.currentData()
        if not voltage or not current:
            self.report_status_label.setText(
                "Excluded-record export unavailable: select voltage and current columns."
            )
            return None
        output = self._save_output_path(
            "Export Excluded Experimental Records",
            "CSV files (*.csv)",
        )
        if output is None:
            return None
        try:
            result = export_excluded_records_csv(
                self._dataset,
                str(voltage),
                str(current),
                output,
            )
        except (FileExistsError, OSError, ValueError) as exc:
            self.report_status_label.setText(
                f"Excluded-record export failed: {exc}"
            )
            return None
        self.report_status_label.setText(
            f"Excluded-record CSV exported: {result}"
        )
        return result

    def export_residual_csv(self) -> Path | None:
        if self._report is None:
            self.generate_report()
        if self._report is None:
            return None
        output = self._save_output_path(
            "Export Residual Results",
            "CSV files (*.csv)",
        )
        if output is None:
            return None
        try:
            result = export_residual_csv(
                self._report, output
            )
        except (FileExistsError, OSError, ValueError) as exc:
            self.report_status_label.setText(
                f"Residual CSV export failed: {exc}"
            )
            return None
        self.report_status_label.setText(
            f"Residual CSV exported: {result}"
        )
        return result

    def export_prediction_csv(self) -> Path | None:
        if self._report is None:
            self.generate_report()
        if self._report is None:
            return None
        output = self._save_output_path(
            "Export Model Prediction Results",
            "CSV files (*.csv)",
        )
        if output is None:
            return None
        try:
            result = export_model_predictions_csv(
                self._report, output
            )
        except (FileExistsError, OSError, ValueError) as exc:
            self.report_status_label.setText(
                f"Prediction CSV export failed: {exc}"
            )
            return None
        self.report_status_label.setText(
            f"Prediction CSV exported: {result}"
        )
        return result

    def choose_csv(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Experimental CSV",
            "",
            "CSV files (*.csv);;All files (*)",
        )
        if path:
            self.import_csv(path)

    def _clear_analysis_results(self) -> None:
        """Clear stale plots, residuals and model eligibility."""
        self._iv_plot = None
        self._residual_analysis = None
        self._model_comparison_status = "Not eligible"
        self._model_name = None
        self._model_parameters = {}
        self._predicted_source_indices = ()
        self._predicted_values_a = ()
        self._current_residual_floor_a = None
        self._report = None
        self.iv_axes.clear()
        self.iv_axes.set_title("No valid experimental I-V plot")
        self.iv_axes.set_xlabel("Measured voltage")
        self.iv_axes.set_ylabel("Measured current")
        self.iv_canvas.draw_idle()
        self.residual_axes.clear()
        self.residual_axes.set_title("No residual analysis")
        self.residual_axes.set_xlabel("Source record index")
        self.residual_axes.set_ylabel("Measured minus predicted current")
        self.residual_canvas.draw_idle()
        self.quality_label.setText(
            "Data quality: import a dataset and select explicit columns."
        )
        self.residual_summary_label.setText(
            "Residuals: no comparison calculated."
        )
        self.model_status_label.setText(
            "Comparison eligibility: Not eligible"
        )
        self.warning_label.setText(
            "No comparison or model validation is performed on this page."
        )
        if hasattr(self, "report_status_label"):
            self.report_status_label.setText("Report: not generated")

    def _on_column_selection_changed(self, _text: str) -> None:
        self._clear_analysis_results()
        self._update_mapping_status()

    @staticmethod
    def _read_positive_float(field: QLineEdit, name: str) -> float:
        try:
            value = float(field.text())
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{name} must be a finite positive number.") from exc
        if not math.isfinite(value) or value <= 0.0:
            raise ValueError(f"{name} must be a finite positive number.")
        return value

    @staticmethod
    def _read_optional_nonnegative_float(
        field: QLineEdit, name: str
    ) -> float | None:
        text = field.text().strip()
        if not text:
            return None
        try:
            value = float(text)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{name} must be finite and nonnegative.") from exc
        if not math.isfinite(value) or value < 0.0:
            raise ValueError(f"{name} must be finite and nonnegative.")
        return value

    def plot_experimental_iv(self) -> None:
        """Plot explicitly selected numeric voltage/current source points."""
        if self._dataset is None:
            self.iv_axes.clear()
            self.iv_canvas.draw_idle()
            self.mapping_status_label.setText(
                "Import a dataset before plotting an I-V curve."
            )
            return
        voltage = self.voltage_column_combo.currentData()
        current = self.current_column_combo.currentData()
        if not voltage or not current:
            self.mapping_status_label.setText(
                "Select a voltage column and a current column."
            )
            return
        if voltage == current:
            self.mapping_status_label.setText(
                "Voltage and current must be different columns."
            )
            return
        try:
            plot_data = prepare_iv_plot_data(
                self._dataset, str(voltage), str(current)
            )
        except (ValueError, KeyError, ExperimentalDataError) as exc:
            self.model_status_label.setText(
                "Comparison eligibility: Not eligible"
            )
            self.quality_label.setText(f"Plot unavailable: {exc}")
            self.iv_axes.clear()
            self.iv_canvas.draw_idle()
            return
        self._iv_plot = plot_data

        voltage_unit = plot_data.x_unit or "Unit not specified"
        current_unit = plot_data.y_unit or "Unit not specified"
        if current_unit == "A":
            plotted_current = tuple(value * 1e3 for value in plot_data.y_values)
            current_axis_label = "Measured current (mA)"
        else:
            plotted_current = plot_data.y_values
            current_axis_label = (
                f"Measured current ({current_unit})"
                if current_unit != "Unit not specified"
                else "Measured current (unit not specified)"
            )
        voltage_axis_label = (
            f"Measured voltage ({voltage_unit})"
            if voltage_unit != "Unit not specified"
            else "Measured voltage (unit not specified)"
        )

        self.iv_axes.clear()
        # Markers only: missing source records are not interpolated or joined.
        self.iv_axes.plot(
            plot_data.x_values,
            plotted_current,
            "o",
            markersize=3.5,
            linewidth=0.0,
            color="#2457A6",
            label=self._dataset.metadata.dataset_name,
        )
        self.iv_axes.set_title(
            f"{self._dataset.metadata.dataset_name} - Measured I-V"
        )
        self.iv_axes.set_xlabel(voltage_axis_label)
        self.iv_axes.set_ylabel(current_axis_label)
        self.iv_axes.grid(True, alpha=0.3)
        self.iv_axes.legend()
        self.iv_figure.tight_layout()
        self.iv_canvas.draw_idle()

        voltage_inspection = self._dataset.column_inspections[str(voltage)]
        current_inspection = self._dataset.column_inspections[str(current)]
        missing_count = sum(
            1
            for x_value, y_value in zip(
                self._dataset.numeric_values[str(voltage)],
                self._dataset.numeric_values[str(current)],
                strict=True,
            )
            if x_value is None or y_value is None
        )
        excluded_indices = plot_data.excluded_record_indices
        invalid_count = max(
            voltage_inspection.invalid_count,
            current_inspection.invalid_count,
        )
        self.quality_label.setText(
            f"Source records: {self._dataset.record_count} | "
            f"Valid plotted: {len(plot_data.record_indices)} | "
            f"Excluded: {plot_data.omitted_record_count} | "
            f"Missing axis values: {missing_count} | "
            f"Invalid numeric values: {invalid_count}\n"
            f"Voltage: {voltage} ({voltage_unit}) | "
            f"Current: {current} ({current_unit})\n"
            f"Excluded source indices: "
            f"{', '.join(str(index) for index in excluded_indices) or 'none'}"
        )
        self.mapping_status_label.setText(
            f"Plot: {voltage} ({voltage_unit}) against "
            f"{current} ({current_unit}). "
            f"{len(plot_data.record_indices)} valid points; "
            f"{plot_data.omitted_record_count} excluded records."
        )

    def _show_residuals(self, residual: ResidualAnalysis) -> None:
        """Display residual results from the measurement uncertainty service."""
        self._residual_analysis = residual
        try:
            self._current_residual_floor_a = float(
                self.current_floor_input.text().strip()
            )
        except (TypeError, ValueError):
            self._current_residual_floor_a = None
        summary = residual.absolute_residual_summary
        relative = residual.relative_residual_summary
        if summary.count:
            absolute_text = (
                f"count={summary.count}, mean={summary.mean:.6g} A, "
                f"std={summary.standard_deviation:.6g} A, "
                f"min={summary.minimum:.6g} A, max={summary.maximum:.6g} A, "
                f"median={summary.median:.6g} A"
            )
            relative_text = (
                f"count={relative.count}, mean={relative.mean:.6g}, "
                f"std={relative.standard_deviation:.6g}, "
                f"min={relative.minimum:.6g}, max={relative.maximum:.6g}, "
                f"median={relative.median:.6g}"
            )
        else:
            absolute_text = "count=0"
            relative_text = "count=0"

        excluded = (
            ", ".join(str(index) for index in residual.excluded_record_indices)
            if residual.excluded_record_indices
            else "none"
        )
        outside = (
            ", ".join(str(index) for index in residual.outside_threshold_indices)
            if residual.outside_threshold_indices
            else "none"
        )
        floor_text_value = self.current_floor_input.text().strip() or "1e-12"
        floor_text = f"{floor_text_value} A"
        uncertainty_status = (
            "Missing: no measurement uncertainty was supplied."
            if residual.combination_status == "missing_uncertainties"
            else residual.combination_status
        )
        self.residual_summary_label.setText(
            f"Absolute residual: {absolute_text}\n"
            f"Relative residual: {relative_text}\n"
            f"Relative residual floor: {floor_text}\n"
            f"Uncertainty: {uncertainty_status}\n"
            f"Outside configured thresholds: {outside}\n"
            f"Excluded source indices: {excluded}\n"
            "Large residuals are not automatically interpreted as defects."
        )

        self.residual_axes.clear()
        x_indices = list(residual.plot_data.source_record_indices)
        residual_values = list(residual.plot_data.signed_residual_a)
        valid = [
            (index, value)
            for index, value in zip(x_indices, residual_values, strict=True)
            if value is not None and math.isfinite(value)
        ]
        if valid:
            indices, values = zip(*valid)
            self.residual_axes.plot(
                indices,
                values,
                "o",
                markersize=3.5,
                color="#b45309",
                label="Signed current residual",
            )
            zero_line = np.zeros(len(indices), dtype=np.float64)
            self.residual_axes.plot(
                indices,
                zero_line,
                "--",
                linewidth=1.0,
                color="#64748b",
                label="Zero residual",
            )
            self.residual_axes.set_xlabel("Source record index")
            self.residual_axes.set_ylabel("Measured minus predicted current (A)")
            self.residual_axes.set_title("Experimental Residual Analysis")
            self.residual_axes.grid(True, alpha=0.3)
            self.residual_axes.legend()
        else:
            self.residual_axes.text(
                0.5,
                0.5,
                "No finite residual points are available",
                ha="center",
                va="center",
                transform=self.residual_axes.transAxes,
            )
        self.residual_figure.tight_layout()
        self.residual_canvas.draw_idle()

    def calculate_comparison(self) -> None:
        """Calculate guarded domain-model predictions and residuals."""
        if self._dataset is None:
            self.model_status_label.setText(
                "Comparison eligibility: Not eligible - import a dataset."
            )
            self.residual_summary_label.setText(
                "Residuals: no dataset available."
            )
            return

        model = self.model_combo.currentData()
        voltage = self.voltage_column_combo.currentData()
        current = self.current_column_combo.currentData()
        if model is None:
            self.model_status_label.setText(
                "Comparison eligibility: Not eligible - select a model."
            )
            return
        if not voltage or not current:
            self.model_status_label.setText(
                "Comparison eligibility: Not eligible - map voltage and current."
            )
            return

        voltage_unit = self._dataset.metadata.units.get(str(voltage))
        current_unit = self._dataset.metadata.units.get(str(current))
        if voltage_unit != "V" or current_unit != "A":
            missing_units = []
            if voltage_unit != "V":
                missing_units.append(f"{voltage}: {voltage_unit or 'Unit not specified'}")
            if current_unit != "A":
                missing_units.append(f"{current}: {current_unit or 'Unit not specified'}")
            self.model_status_label.setText(
                "Comparison eligibility: Not eligible - SI voltage/current "
                "units are required. " + "; ".join(missing_units)
            )
            self.warning_label.setText(
                "Measurement units are unknown or not SI-compatible; no "
                "theoretical comparison was calculated."
            )
            return

        try:
            floor = self._read_positive_float(
                self.current_floor_input, "Relative residual floor"
            )
            absolute_threshold = self._read_optional_nonnegative_float(
                self.absolute_threshold_input,
                "Absolute residual threshold",
            )
            sigma_threshold = self._read_optional_nonnegative_float(
                self.sigma_threshold_input,
                "Uncertainty threshold",
            )
        except ValueError as exc:
            self.model_status_label.setText(
                f"Comparison eligibility: Not eligible - {exc}"
            )
            return

        config = ResidualConfig(
            reference_current_floor_a=floor,
            absolute_residual_threshold_a=absolute_threshold,
            uncertainty_sigma_threshold=sigma_threshold,
        )

        if model == "diode":
            if self._dataset.metadata.device_type not in {None, "diode"}:
                self.model_status_label.setText(
                    "Comparison eligibility: Not eligible - the dataset is "
                    "not identified as a diode."
                )
                return
            try:
                saturation = self._read_positive_float(
                    self.saturation_current_input,
                    "Saturation current",
                )
                ideality = self._read_positive_float(
                    self.ideality_factor_input,
                    "Ideality factor",
                )
                temperature = self._read_positive_float(
                    self.temperature_input,
                    "Temperature",
                )
            except ValueError as exc:
                self.model_status_label.setText(
                    f"Comparison eligibility: Not eligible - {exc}. "
                    "Temperature and physical parameters must be explicitly supplied."
                )
                self.warning_label.setText(
                    "The Shockley comparison is unavailable: temperature and/or "
                    "physical parameters are missing. No parameters were fitted "
                    "or invented."
                )
                return

            units = dict(self._dataset.metadata.units)
            units[str(voltage)] = "V"
            units[str(current)] = "A"
            units["temperature_K"] = "K"
            units["saturation_current_A"] = "A"
            units["ideality_factor"] = "1"
            metadata = replace(
                self._dataset.metadata,
                device_type="diode",
                column_roles={
                    "diode_voltage_V": str(voltage),
                    "current_A": str(current),
                },
                measurement_conditions={"temperature_K": temperature},
                model_parameters={
                    "saturation_current_A": saturation,
                    "ideality_factor": ideality,
                },
                units=units,
            )
            comparison_dataset = replace(
                self._dataset,
                metadata=metadata,
            )
            assessment = assess_model_comparison(
                comparison_dataset, "diode"
            )
            if assessment.status.value == "incompatible":
                self.model_status_label.setText(
                    "Comparison eligibility: Not eligible - " +
                    "; ".join(assessment.reasons)
                )
                return
            try:
                plot_data = prepare_iv_plot_data(
                    self._dataset, str(voltage), str(current)
                )
            except ValueError as exc:
                self.model_status_label.setText(
                    f"Comparison eligibility: Not eligible - {exc}"
                )
                return

            try:
                predicted = np.asarray(
                    shockley_diode_current(
                        np.asarray(plot_data.x_values, dtype=np.float64),
                        saturation,
                        ideality,
                        temperature,
                    ),
                    dtype=np.float64,
                )
            except (ValueError, OverflowError) as exc:
                self.model_status_label.setText(
                    f"Comparison eligibility: Not eligible - {exc}"
                )
                return

            measured = np.asarray(plot_data.y_values, dtype=np.float64)
            provenance_value = (
                self._dataset.metadata.provenance_status.value
                if isinstance(
                    self._dataset.metadata.provenance_status,
                    ProvenanceStatus,
                )
                else str(self._dataset.metadata.provenance_status)
            )
            if provenance_value.upper() not in {
                "EXPERIMENTAL",
                "PROCESSED_EXPERIMENTAL",
            }:
                self.model_status_label.setText(
                    "Comparison eligibility: Not eligible - residual analysis "
                    "requires explicit experimental or processed-experimental "
                    "provenance."
                )
                self.residual_summary_label.setText(
                    "Residuals unavailable: source provenance is unknown or "
                    "unverified."
                )
                self.residual_axes.clear()
                self.residual_canvas.draw_idle()
                return
            residual = calculate_experimental_residuals(
                device_type="diode",
                provenance_status=provenance_value,
                measured_current_a=measured,
                predicted_current_a=predicted,
                source_record_indices=plot_data.record_indices,
                config=config,
            )
            if assessment.status.value == "comparable":
                try:
                    complete_comparison = compare_with_model(
                        comparison_dataset, "diode"
                    )
                    status = "Comparison calculated"
                    _ = complete_comparison
                except ExperimentalDataError:
                    status = "Eligible for exploratory comparison"
            else:
                status = "Eligible for exploratory comparison"
            self.model_status_label.setText(
                f"Comparison eligibility: {status}\n"
                "Calculated values are not experimental model validation."
            )
            self._model_comparison_status = status
            self._model_name = "Shockley PN-junction diode"
            self._model_parameters = {
                "Saturation current (A)": saturation,
                "Ideality factor": ideality,
                "Temperature (K)": temperature,
            }
            self._predicted_source_indices = plot_data.record_indices
            self._predicted_values_a = tuple(float(value) for value in predicted)
            self._show_residuals(residual)
            return

        if model == "nmos":
            if self._dataset.metadata.device_type not in {None, "nmos"}:
                self.model_status_label.setText(
                    "Comparison eligibility: Not eligible - the dataset is "
                    "not identified as NMOS."
                )
                return
            gate = self.nmos_gate_column_combo.currentData()
            drain = self.nmos_drain_column_combo.currentData()
            if not gate or not drain:
                self.model_status_label.setText(
                    "Comparison eligibility: Not eligible - select explicit "
                    "NMOS VGS and VDS columns."
                )
                return
            if (
                self._dataset.metadata.units.get(str(gate)) != "V"
                or self._dataset.metadata.units.get(str(drain)) != "V"
            ):
                self.model_status_label.setText(
                    "Comparison eligibility: Not eligible - NMOS VGS and VDS "
                    "must both have explicit SI unit V."
                )
                return
            try:
                threshold = self._read_positive_float(
                    self.threshold_voltage_input, "NMOS threshold voltage"
                )
                mobility = self._read_positive_float(
                    self.mobility_input, "NMOS mobility"
                )
                oxide = self._read_positive_float(
                    self.oxide_input, "NMOS oxide capacitance"
                )
                width = self._read_positive_float(
                    self.width_input, "NMOS channel width"
                )
                length = self._read_positive_float(
                    self.length_input, "NMOS channel length"
                )
                temperature = self._read_positive_float(
                    self.temperature_input, "NMOS temperature"
                )
            except ValueError as exc:
                self.model_status_label.setText(
                    f"Comparison eligibility: Not eligible - {exc}. "
                    "All NMOS parameters and temperature must be supplied."
                )
                return

            units = dict(self._dataset.metadata.units)
            units[str(gate)] = "V"
            units[str(drain)] = "V"
            units[str(current)] = "A"
            units["temperature_K"] = "K"
            units["threshold_voltage_V"] = "V"
            units["electron_mobility_m2_per_V_s"] = "m^2/(V s)"
            units["oxide_capacitance_F_per_m2"] = "F/m^2"
            units["channel_width_m"] = "m"
            units["channel_length_m"] = "m"
            metadata = replace(
                self._dataset.metadata,
                device_type="nmos",
                column_roles={
                    "gate_source_voltage_V": str(gate),
                    "drain_source_voltage_V": str(drain),
                    "current_A": str(current),
                },
                measurement_conditions={"temperature_K": temperature},
                model_parameters={
                    "threshold_voltage_V": threshold,
                    "electron_mobility_m2_per_V_s": mobility,
                    "oxide_capacitance_F_per_m2": oxide,
                    "channel_width_m": width,
                    "channel_length_m": length,
                },
                units=units,
            )
            comparison_dataset = replace(self._dataset, metadata=metadata)
            assessment = assess_model_comparison(comparison_dataset, "nmos")
            if assessment.status.value != "comparable":
                status = "Eligible for exploratory comparison"
                if assessment.status.value == "incompatible":
                    status = "Not eligible"
            else:
                status = "Comparison calculated"

            try:
                gate_values = comparison_dataset.numeric_values[str(gate)]
                drain_values = comparison_dataset.numeric_values[str(drain)]
                current_values = comparison_dataset.numeric_values[str(current)]
                paired_indices: list[int] = []
                paired_gate: list[float] = []
                paired_drain: list[float] = []
                paired_measured: list[float] = []
                for index, (vgs, vds, id_value) in enumerate(
                    zip(gate_values, drain_values, current_values, strict=True),
                    start=1,
                ):
                    if vgs is not None and vds is not None and id_value is not None:
                        paired_indices.append(index)
                        paired_gate.append(vgs)
                        paired_drain.append(vds)
                        paired_measured.append(id_value)
                predicted = np.asarray(
                    nmos_drain_current(
                        np.asarray(paired_gate, dtype=np.float64),
                        np.asarray(paired_drain, dtype=np.float64),
                        threshold,
                        mobility,
                        oxide,
                        width,
                        length,
                    ),
                    dtype=np.float64,
                )
                provenance_value = (
                    self._dataset.metadata.provenance_status.value
                    if isinstance(
                        self._dataset.metadata.provenance_status,
                        ProvenanceStatus,
                    )
                    else str(self._dataset.metadata.provenance_status)
                )
                if provenance_value.upper() not in {
                    "EXPERIMENTAL",
                    "PROCESSED_EXPERIMENTAL",
                }:
                    self.model_status_label.setText(
                        "Comparison eligibility: Not eligible - residual "
                        "analysis requires explicit experimental provenance."
                    )
                    self.residual_summary_label.setText(
                        "Residuals unavailable: source provenance is unknown "
                        "or unverified."
                    )
                    return
                residual = calculate_experimental_residuals(
                    device_type="nmos",
                    provenance_status=provenance_value,
                    measured_current_a=paired_measured,
                    predicted_current_a=predicted,
                    source_record_indices=tuple(paired_indices),
                    config=config,
                )
            except (ValueError, OverflowError, KeyError) as exc:
                self.model_status_label.setText(
                    f"Comparison eligibility: Not eligible - {exc}"
                )
                return
            self.model_status_label.setText(
                f"Comparison eligibility: {status}\n"
                "Calculated values are not experimental model validation."
            )
            self._model_comparison_status = status
            self._model_name = "Ideal long-channel NMOS square-law"
            self._model_parameters = {
                "Threshold voltage (V)": threshold,
                "Electron mobility (m^2/(V s))": mobility,
                "Oxide capacitance (F/m^2)": oxide,
                "Channel width (m)": width,
                "Channel length (m)": length,
                "Temperature context (K)": temperature,
            }
            self._predicted_source_indices = residual.plot_data.source_record_indices
            self._predicted_values_a = tuple(
                float(value)
                for value in predicted
                if math.isfinite(float(value))
            )
            self._show_residuals(residual)

    def import_csv(self, path: str | Path) -> ExperimentalDataset | None:
        """Import and inspect a selected CSV with explicit parsing options."""
        selected = Path(path)
        self._clear_analysis_results()
        for field in (
            self.saturation_current_input,
            self.ideality_factor_input,
            self.temperature_input,
            self.threshold_voltage_input,
            self.mobility_input,
            self.oxide_input,
            self.width_input,
            self.length_input,
            self.absolute_threshold_input,
            self.sigma_threshold_input,
        ):
            field.clear()
        self.current_floor_input.setText("1e-12")
        self.file_label.setText(str(selected))
        self.status_label.setText("Inspecting CSV...")
        self.status_label.repaint()
        self.warning_label.setText(
            "No comparison or model validation is performed on this page."
        )

        if self._looks_synthetic(selected):
            self._dataset = None
            self._classification = "Synthetic"
            self.classification_label.setText("Classification: Synthetic")
            self.status_label.setText(
                "Synthetic data was rejected from the experimental import pathway."
            )
            self.warning_label.setText(
                "Synthetic datasets must remain in the synthetic-data workflow."
            )
            self._clear_dataset_display()
            self.warning_label.setText(
                "Synthetic datasets must remain in the synthetic-data workflow."
            )
            return None

        metadata = self._load_sidecar_metadata(selected)
        if metadata is None:
            metadata = ExperimentalDatasetMetadata(
                dataset_name=selected.stem,
                provenance_status=ProvenanceStatus.UNVERIFIED,
                source=f"Local CSV: {selected.name}",
                license=None,
                known_limitations=(
                    "Source provenance has not been verified.",
                    "Measurement conditions and units may be unavailable.",
                ),
            )

        try:
            dataset = import_experimental_csv(
                selected,
                metadata,
                delimiter=self.delimiter_combo.currentData(),
                encoding=self.encoding_combo.currentData(),
                decimal_separator=self.decimal_combo.currentData(),
            )
        except (ExperimentalDataError, LookupError, OSError, UnicodeError, ValueError) as exc:
            self._dataset = None
            self._classification = "Unknown/unclassified"
            self.classification_label.setText(
                "Classification: Unknown/unclassified"
            )
            self.status_label.setText(f"Import failed: {exc}")
            self.status_label.setStyleSheet("color: #b42318;")
            self.warning_label.setText(
                "The source was not verified and no measurements were modified."
            )
            self._clear_dataset_display()
            self.warning_label.setText(
                "The source was not verified and no measurements were modified."
            )
            return None

        self.status_label.setStyleSheet("color: #475569;")
        self._dataset = dataset
        if isinstance(metadata.provenance_status, ProvenanceStatus):
            if metadata.provenance_status is ProvenanceStatus.UNVERIFIED:
                self._classification = "Unknown/unclassified"
            else:
                self._classification = "Experimental"
        else:
            self._classification = "Unknown/unclassified"
        self._update_dataset_display(dataset)
        if dataset.record_count > PREVIEW_LIMIT:
            self.status_label.setText(
                f"Import complete: preview limited to {PREVIEW_LIMIT} of "
                f"{dataset.record_count} records."
            )
        else:
            self.status_label.setText(
                f"Import complete: {dataset.record_count} records inspected."
            )
        return dataset

    @staticmethod
    def _looks_synthetic(path: Path) -> bool:
        try:
            with path.open("r", newline="", encoding="utf-8-sig") as file:
                reader = csv.DictReader(file)
                if reader.fieldnames is None:
                    return False
                normalized = {
                    name.strip().casefold(): name
                    for name in reader.fieldnames
                    if name is not None
                }
                label_column = normalized.get("dataset_label")
                if label_column is None:
                    return False
                for row in reader:
                    if str(row.get(label_column, "")).strip().upper() == "SYNTHETIC":
                        return True
        except (OSError, UnicodeError, csv.Error):
            return False
        return False

    @staticmethod
    def _load_sidecar_metadata(path: Path) -> ExperimentalDatasetMetadata | None:
        sidecar = path.with_name("metadata.json")
        if not sidecar.is_file():
            return None
        try:
            values = json.loads(sidecar.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            return None
        if not isinstance(values, dict):
            return None
        provenance = values.get("provenance_status", "EXPERIMENTAL")
        device = values.get("device", {})
        device_type = (
            device.get("device_type")
            if isinstance(device, dict)
            else None
        )
        if isinstance(device_type, str) and device_type.lower() in {
            "1n4004",
            "1n4148",
            "diode",
        }:
            device_type = "diode"
        documented = values.get("documented_measurement", {})
        units = (
            documented.get("units", {})
            if isinstance(documented, dict)
            else {}
        )
        return ExperimentalDatasetMetadata(
            dataset_name=str(values.get("dataset_name", path.stem)),
            provenance_status=provenance,
            source=str(values.get("publisher") or values.get("repository_name") or path.name),
            source_url=values.get("source_url"),
            publication_doi=values.get("publication_doi"),
            license=(
                values.get("license", {}).get("measurement_data")
                if isinstance(values.get("license"), dict)
                else values.get("license")
            ),
            device_type=device_type,
            semiconductor_material=(
                device.get("semiconductor_material")
                if isinstance(device, dict)
                else None
            ),
            measurement_variables={},
            units=units if isinstance(units, dict) else {},
            measurement_conditions={
                "temperature_K": values["temperature_k"]
                for key in ("temperature_k",)
                if isinstance(values.get(key), (int, float))
            },
            column_roles={
                "diode_voltage_V": "v_meas",
                "current_A": "i_meas",
            },
            model_parameters={},
            known_limitations=tuple(
                values.get("known_limitations", ())
                if isinstance(values.get("known_limitations", ()), (list, tuple))
                else ()
            ),
            additional_metadata={
                "repository": str(values.get("repository_name", "")),
                "instrument": str(values.get("instrument", "")),
                "dataset_filename": str(values.get("dataset_filename", "")),
                "archive_sha256": str(values.get("archive_sha256", ""))
                if values.get("archive_sha256")
                else None,
            },
        )

    def _clear_dataset_display(self) -> None:
        self._clear_analysis_results()
        self.summary_label.setText("No dataset available")
        self.dataset_info_label.setText("Dataset information: not imported")
        self.columns_label.setText("Available columns: none")
        self.provenance_label.setText("Provenance: unknown")
        self.voltage_column_combo.blockSignals(True)
        self.voltage_column_combo.clear()
        self.voltage_column_combo.blockSignals(False)
        self.current_column_combo.blockSignals(True)
        self.current_column_combo.clear()
        self.current_column_combo.blockSignals(False)
        self.mapping_status_label.setText(
            "No valid dataset is available for column mapping."
        )
        self.model_status_label.setText("Comparison eligibility: Not eligible")
        self.quality_label.setText(
            "Data quality: no dataset or selected columns."
        )
        self.residual_summary_label.setText(
            "Residuals: no comparison calculated."
        )
        self.iv_axes.clear()
        self.iv_canvas.draw_idle()
        self.residual_axes.clear()
        self.residual_canvas.draw_idle()
        self.table.setRowCount(0)
        self.table.setColumnCount(0)

    def _update_dataset_display(self, dataset: ExperimentalDataset) -> None:
        summary = dataset.summary
        missing = summary.missing_cell_count
        invalid = summary.invalid_value_count
        numeric_names = tuple(
            name
            for name, inspection in dataset.column_inspections.items()
            if inspection.kind is ColumnKind.NUMERIC
        )
        mixed_names = tuple(
            name
            for name, inspection in dataset.column_inspections.items()
            if inspection.kind is ColumnKind.MIXED
        )
        duplicate_count = sum(
            len(group) for group in dataset.duplicate_record_groups
        )

        self.classification_label.setText(
            f"Classification: {self._classification}"
        )
        if self._classification == "Unknown/unclassified":
            warning = (
                "Source has not been verified. No experimental provenance "
                "or model validation has been established."
            )
        elif self._classification == "Synthetic":
            warning = "Synthetic dataset label was detected."
        else:
            warning = "The source is marked experimental in the supplied metadata."
        self.warning_label.setText(warning)

        units_text = ", ".join(
            f"{name}: {inspection.unit or 'Unit not specified'}"
            for name, inspection in dataset.column_inspections.items()
        )
        self.summary_label.setText(
            f"{dataset.record_count} records | "
            f"{summary.column_count} columns | "
            f"{missing} missing cells | "
            f"{invalid} invalid values"
        )
        self.dataset_info_label.setText(
            f"Dataset: {dataset.metadata.dataset_name}\n"
            f"Numeric columns: {', '.join(numeric_names) or 'none'}\n"
            f"Mixed columns: {', '.join(mixed_names) or 'none'}\n"
            f"Duplicate record groups: {len(dataset.duplicate_record_groups)} "
            f"(duplicate rows: {duplicate_count})"
        )
        self.columns_label.setText(
            f"Available columns: {', '.join(dataset.columns)}\n"
            f"Units: {units_text or 'not specified'}"
        )
        license_text = dataset.metadata.license or "not specified"
        provenance_text = dataset.metadata.provenance_status.value
        source_text = dataset.metadata.source or "not specified"
        self.provenance_label.setText(
            f"Provenance: {provenance_text}\n"
            f"Source: {source_text}\n"
            f"Licence: {license_text}"
        )

        self.voltage_column_combo.blockSignals(True)
        self.current_column_combo.blockSignals(True)
        self.voltage_column_combo.clear()
        self.current_column_combo.clear()
        self.voltage_column_combo.addItem("Not selected", None)
        self.current_column_combo.addItem("Not selected", None)
        for column in dataset.columns:
            self.voltage_column_combo.addItem(column, column)
            self.current_column_combo.addItem(column, column)
        self.nmos_gate_column_combo.blockSignals(True)
        self.nmos_drain_column_combo.blockSignals(True)
        self.nmos_gate_column_combo.clear()
        self.nmos_drain_column_combo.clear()
        self.nmos_gate_column_combo.addItem("Not selected", None)
        self.nmos_drain_column_combo.addItem("Not selected", None)
        for column in dataset.columns:
            self.nmos_gate_column_combo.addItem(column, column)
            self.nmos_drain_column_combo.addItem(column, column)
        self.nmos_gate_column_combo.blockSignals(False)
        self.nmos_drain_column_combo.blockSignals(False)
        for combo, role in (
            (self.voltage_column_combo, "diode_voltage_V"),
            (self.current_column_combo, "current_A"),
        ):
            suggested = dataset.metadata.column_roles.get(role)
            if suggested is not None:
                index = combo.findData(suggested)
                if index >= 0:
                    combo.setCurrentIndex(index)
        self.voltage_column_combo.blockSignals(False)
        self.current_column_combo.blockSignals(False)
        self._populate_preview(dataset)
        self._update_mapping_status()

    def _populate_preview(self, dataset: ExperimentalDataset) -> None:
        preview_count = min(dataset.record_count, PREVIEW_LIMIT)
        self.table.setColumnCount(len(dataset.columns) + 1)
        self.table.setHorizontalHeaderLabels(("Source index", *dataset.columns))
        self.table.setRowCount(preview_count)
        for row_index, row in enumerate(dataset.rows[:preview_count]):
            source_item = QTableWidgetItem(str(row_index + 1))
            source_item.setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            self.table.setItem(row_index, 0, source_item)
            for column_index, column in enumerate(dataset.columns, start=1):
                raw_value = row[column]
                display = raw_value if raw_value != "" else "<missing>"
                item = QTableWidgetItem(display)
                stripped = raw_value.strip()
                missing_tokens = {"", "na", "n/a", "null", "none"}
                if stripped.casefold() in missing_tokens:
                    item.setBackground(Qt.GlobalColor.yellow)
                else:
                    try:
                        token = stripped
                        if dataset.decimal_separator == ",":
                            if "." in token:
                                raise ValueError
                            token = token.replace(",", ".")
                        elif "," in token:
                            raise ValueError
                        numeric_value = float(token)
                        if not numeric_value == numeric_value or numeric_value in (
                            float("inf"),
                            float("-inf"),
                        ):
                            item.setBackground(Qt.GlobalColor.red)
                    except (ValueError, OverflowError):
                        inspection = dataset.column_inspections[column]
                        if inspection.kind is not ColumnKind.TEXT:
                            item.setBackground(Qt.GlobalColor.red)
                self.table.setItem(row_index, column_index, item)
        self.table.resizeColumnsToContents()
        if dataset.record_count > PREVIEW_LIMIT:
            self.status_label.setText(
                f"Import complete: preview limited to {PREVIEW_LIMIT} of "
                f"{dataset.record_count} records."
            )

    def _update_mapping_status(self) -> None:
        if self._dataset is None:
            return
        voltage = self.voltage_column_combo.currentData()
        current = self.current_column_combo.currentData()
        if voltage is None or current is None:
            self.mapping_status_label.setText(
                "Select one voltage and one current column."
            )
            return
        if voltage == current:
            self.mapping_status_label.setText(
                "Voltage and current must be different columns."
            )
            return
        for label, column in (("Voltage", voltage), ("Current", current)):
            inspection = self._dataset.column_inspections[column]
            if inspection.kind is ColumnKind.TEXT:
                self.mapping_status_label.setText(
                    f"{label} column {column!r} is text-only and incompatible."
                )
                return
            if inspection.kind is ColumnKind.EMPTY:
                self.mapping_status_label.setText(
                    f"{label} column {column!r} has no values and is incompatible."
                )
                return
        self.mapping_status_label.setText(
            f"Mapping: {voltage} (X) and {current} (Y). "
            "Invalid or missing axis values will remain excluded, not removed."
        )
