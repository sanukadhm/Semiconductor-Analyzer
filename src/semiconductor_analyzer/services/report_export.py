"""PDF and CSV export for structured experimental analysis reports."""

import csv
import math
from pathlib import Path
from typing import Iterable, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    Image,
    LongTable,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from semiconductor_analyzer.services.experimental_data import ExperimentalDataset
from semiconductor_analyzer.services.report_generation import (
    ExperimentalAnalysisReport,
)


def _ensure_output(path: str | Path, overwrite: bool) -> Path:
    output = Path(path)
    if output.is_dir():
        raise IsADirectoryError(f"Output path is a directory: {output}")
    if output.exists() and not overwrite:
        raise FileExistsError(
            f"Refusing to overwrite existing file: {output}"
        )
    output.parent.mkdir(parents=True, exist_ok=True)
    return output


def export_valid_measurements_csv(
    dataset: ExperimentalDataset,
    voltage_column: str,
    current_column: str,
    output_path: str | Path,
    *,
    overwrite: bool = False,
) -> Path:
    """Export finite paired voltage/current values with source indices."""
    output = _ensure_output(output_path, overwrite)
    if voltage_column not in dataset.numeric_values:
        raise ValueError(f"{voltage_column!r} is not numeric.")
    if current_column not in dataset.numeric_values:
        raise ValueError(f"{current_column!r} is not numeric.")
    voltage_unit = dataset.metadata.units.get(voltage_column) or "unknown"
    current_unit = dataset.metadata.units.get(current_column) or "unknown"
    voltage_values = dataset.numeric_values[voltage_column]
    current_values = dataset.numeric_values[current_column]
    with output.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(
            (
                "source_record_index",
                f"{voltage_column}_SI_{voltage_unit}",
                f"{current_column}_SI_{current_unit}",
                "status",
            )
        )
        for index, (voltage, current) in enumerate(
            zip(voltage_values, current_values, strict=True), start=1
        ):
            if (
                voltage is not None
                and current is not None
                and math.isfinite(voltage)
                and math.isfinite(current)
            ):
                writer.writerow((index, voltage, current, "VALID"))
    return output.resolve()


def export_excluded_records_csv(
    dataset: ExperimentalDataset,
    voltage_column: str,
    current_column: str,
    output_path: str | Path,
    *,
    overwrite: bool = False,
) -> Path:
    """Export raw excluded axis records instead of silently removing them."""
    output = _ensure_output(output_path, overwrite)
    voltage_values = dataset.numeric_values.get(voltage_column)
    current_values = dataset.numeric_values.get(current_column)
    if voltage_values is None or current_values is None:
        raise ValueError("Voltage and current columns must be numeric.")
    with output.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(
            (
                "source_record_index",
                f"{voltage_column}_raw",
                f"{current_column}_raw",
                "excluded_reason",
            )
        )
        for index, row in enumerate(dataset.rows, start=1):
            voltage = voltage_values[index - 1]
            current = current_values[index - 1]
            if voltage is None or current is None:
                reasons: list[str] = []
                if voltage is None:
                    reasons.append("missing_or_invalid_voltage")
                if current is None:
                    reasons.append("missing_or_invalid_current")
                writer.writerow(
                    (
                        index,
                        row.get(voltage_column, ""),
                        row.get(current_column, ""),
                        ";".join(reasons),
                    )
                )
    return output.resolve()


def export_residual_csv(
    report,
    output_path: str | Path,
    *,
    overwrite: bool = False,
) -> Path:
    """Export residual records and threshold status with source indices."""
    output = _ensure_output(output_path, overwrite)
    residual = report.residual
    if not residual.available:
        raise ValueError("Residual analysis is not available.")
    outside = set(residual.outside_threshold_indices)
    absolute = dict(residual.absolute_residuals)
    relative = dict(residual.relative_residuals)
    with output.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(
            (
                "source_record_index",
                "signed_residual_A",
                "absolute_residual_A",
                "relative_absolute_residual",
                "outside_configured_threshold",
            )
        )
        for index, signed in residual.signed_residuals:
            writer.writerow(
                (
                    index,
                    "" if signed is None else signed,
                    "" if absolute.get(index) is None else absolute[index],
                    "" if relative.get(index) is None else relative[index],
                    "TRUE" if index in outside else "FALSE",
                )
            )
    return output.resolve()


def export_model_predictions_csv(
    report,
    output_path: str | Path,
    *,
    overwrite: bool = False,
) -> Path:
    """Export theoretical values as calculated data, separate from measurements."""
    output = _ensure_output(output_path, overwrite)
    comparison = report.comparison
    if (
        comparison.status not in {"Comparison calculated", "Eligible for exploratory comparison"}
        or not comparison.predicted_source_indices
    ):
        raise ValueError("Model prediction data are not available.")
    with output.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(
            (
                "source_record_index",
                "calculated_current_A",
                "calculation_status",
                "model",
            )
        )
        for index, value in zip(
            comparison.predicted_source_indices,
            comparison.predicted_values_a,
            strict=True,
        ):
            writer.writerow(
                (index, value, "CALCULATED_NOT_MEASURED", comparison.model or "")
            )
    return output.resolve()


def _safe_text(value: object) -> str:
    text = str(value) if value is not None else "Not provided"
    replacements = {
        "\u00b5": "micro",
        "\u03bc": "micro",
        "\u0394": "Delta ",
        "\u2212": "-",
        "\u2013": "-",
        "\u2014": "-",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    return text


def _table(rows: Iterable[Sequence[object]], widths: Sequence[float]) -> Table:
    prepared = [[Paragraph(_safe_text(cell), getSampleStyleSheet()["BodyText"]) for cell in row]
                for row in rows]
    table = LongTable(prepared, colWidths=widths, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#17324D")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#F8FAFC")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return table


def export_experimental_report_pdf(
    report,
    output_path: str | Path,
    *,
    overwrite: bool = False,
) -> Path:
    """Create a professional PDF using ReportLab Platypus."""
    output = _ensure_output(output_path, overwrite)
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="CoverTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=24,
        leading=29,
        textColor=colors.HexColor("#17324D"),
        alignment=TA_RIGHT,
    ))
    styles.add(ParagraphStyle(
        name="Section",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=14,
        leading=18,
        textColor=colors.HexColor("#17324D"),
        spaceBefore=10,
        spaceAfter=6,
    ))

    def header_footer(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(colors.HexColor("#17324D"))
        canvas.rect(0, A4[1] - 12 * mm, A4[0], 12 * mm, fill=1, stroke=0)
        canvas.setFillColor(colors.white)
        canvas.setFont("Helvetica-Bold", 8)
        canvas.drawString(18 * mm, A4[1] - 8 * mm, "SEMICONDUCTOR ANALYZER")
        canvas.setFillColor(colors.HexColor("#64748B"))
        canvas.setFont("Helvetica", 8)
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm,
                               f"Page {doc.page}")
        canvas.restoreState()

    document = SimpleDocTemplate(
        str(output),
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=20 * mm,
        bottomMargin=16 * mm,
        title=report.title,
        author="Semiconductor Analyzer",
    )
    story: list[object] = []
    story.extend([
        Spacer(1, 35 * mm),
        Paragraph("SEMICONDUCTOR ANALYZER", styles["Heading2"]),
        Paragraph(_safe_text(report.title), styles["CoverTitle"]),
        Spacer(1, 12 * mm),
        Paragraph(
            f"<b>Scientific classification:</b> {_safe_text(report.classification)}",
            styles["BodyText"],
        ),
        Paragraph(
            f"<b>Report version:</b> {_safe_text(report.report_version)}",
            styles["BodyText"],
        ),
        Paragraph(
            f"<b>Generated:</b> "
            f"{report.generated_at.isoformat(timespec='seconds')}",
            styles["BodyText"],
        ),
        Paragraph(
            f"<b>Software:</b> {_safe_text(report.software_version)}",
            styles["BodyText"],
        ),
        Spacer(1, 20 * mm),
        PageBreak(),
    ])

    def section(title: str) -> None:
        story.append(Paragraph(title, styles["Section"]))

    section("Executive Summary")
    quality = report.quality
    story.append(Paragraph(
        f"The report contains {_safe_text(report.identity.dataset_name)}, "
        f"a {_safe_text(report.classification.lower())} dataset with "
        f"{quality.total_records} source records. "
        f"{quality.valid_plotted_records} records are available for the "
        f"selected I-V plot and {quality.excluded_records} records are excluded.",
        styles["BodyText"],
    ))
    story.append(Paragraph(
        "Theoretical comparison status: "
        f"{_safe_text(report.comparison.status)}. "
        "Residual flags indicate model deviations only, not confirmed defects.",
        styles["BodyText"],
    ))

    section("Dataset Identity and Provenance")
    identity_rows = [
        ("Filename", report.identity.filename),
        ("Dataset name", report.identity.dataset_name),
        ("Source", report.identity.source),
        ("Source URL", report.identity.source_url or "Not provided"),
        ("Publication DOI", report.identity.publication_doi or "Not provided"),
        ("Licence", report.identity.licence),
        ("Dataset SHA-256", report.identity.dataset_hash_sha256 or "Not provided"),
        ("Archive SHA-256", report.identity.archive_hash_sha256 or "Not provided"),
    ]
    story.append(_table([("Field", "Value"), *identity_rows], [45 * mm, 125 * mm]))

    section("Measurement Conditions")
    condition_rows = [("Field", "Value")]
    condition_rows.extend(
        (key, value) for key, value in report.measurement_conditions.items()
    )
    story.append(_table(condition_rows, [55 * mm, 115 * mm]))

    section("Data Quality Assessment")
    quality_rows = [
        ("Total source records", quality.total_records),
        ("Valid plotted records", quality.valid_plotted_records),
        ("Excluded records", quality.excluded_records),
        ("Missing values", quality.missing_values),
        ("Invalid values", quality.invalid_values),
        ("Voltage column", quality.voltage_column or "Not selected"),
        ("Voltage unit", quality.voltage_unit),
        ("Current column", quality.current_column or "Not selected"),
        ("Current unit", quality.current_unit),
        ("Excluded source indices",
         ", ".join(str(index) for index in quality.excluded_record_indices)
         or "none"),
        ("Duplicate record groups",
         "; ".join(str(group) for group in quality.duplicate_record_groups)
         or "none"),
    ]
    story.append(_table([("Field", "Value"), *quality_rows], [55 * mm, 115 * mm]))

    section("Experimental I-V Analysis")
    if report.iv_points:
        tmp = output.parent / f".{output.stem}_iv.png"
        figure, axis = plt.subplots(figsize=(6.8, 4.2))
        indices, voltages, currents = zip(*report.iv_points)
        axis.plot(voltages, currents, "o", markersize=3, color="#2457A6")
        axis.set_title(report.identity.dataset_name)
        axis.set_xlabel(f"Measured voltage ({report.quality.voltage_unit})")
        axis.set_ylabel(f"Measured current ({report.quality.current_unit})")
        axis.grid(True, alpha=0.3)
        figure.tight_layout()
        figure.savefig(tmp, dpi=150)
        plt.close(figure)
        story.append(Image(str(tmp), width=165 * mm, height=102 * mm))
        story.append(Paragraph(
            f"{len(report.iv_points)} valid points; "
            f"{quality.excluded_records} excluded records. "
            "Source order is preserved and excluded gaps are not connected.",
            styles["BodyText"],
        ))
    else:
        story.append(Paragraph(
            "Experimental I-V graph unavailable: no valid paired measurements.",
            styles["BodyText"],
        ))

    section("Theoretical Model Comparison")
    story.append(Paragraph(
        f"<b>Status:</b> {_safe_text(report.comparison.status)}",
        styles["BodyText"],
    ))
    story.append(Paragraph(
        f"Model: {_safe_text(report.comparison.model or 'Not selected')}",
        styles["BodyText"],
    ))
    if report.comparison.parameters:
        parameter_rows = [("Parameter", "Explicit value")]
        parameter_rows.extend(
            (key, value) for key, value in report.comparison.parameters.items()
        )
        story.append(_table(parameter_rows, [70 * mm, 100 * mm]))
    else:
        story.append(Paragraph(
            "No model parameters were supplied or fitted.",
            styles["BodyText"],
        ))
    if report.comparison.assumptions:
        story.append(Paragraph(
            "Assumptions/limitations: " +
            "; ".join(_safe_text(value) for value in report.comparison.assumptions),
            styles["BodyText"],
        ))

    section("Residual Analysis")
    residual = report.residual
    if residual.available:
        story.append(Paragraph(
            f"<b>Convention:</b> {_safe_text(residual.convention)}",
            styles["BodyText"],
        ))
        story.append(Paragraph(
            f"Current floor: "
            f"{residual.current_floor_a if residual.current_floor_a is not None else 'Not provided'} A",
            styles["BodyText"],
        ))
        story.append(Paragraph(
            f"Uncertainty: {_safe_text(residual.uncertainty_status)}",
            styles["BodyText"],
        ))
        residual_rows = [("Metric", "Value")]
        for name, value in residual.absolute_summary.items():
            residual_rows.append((f"Absolute residual - {name}", value))
        for name, value in residual.relative_summary.items():
            residual_rows.append((f"Relative residual - {name}", value))
        residual_rows.append(
            (
                "Outside threshold source indices",
                ", ".join(str(index) for index in residual.outside_threshold_indices)
                or "none",
            )
        )
        story.append(_table(residual_rows, [75 * mm, 95 * mm]))
    else:
        story.append(Paragraph(
            "Residual analysis unavailable: no valid comparison result.",
            styles["BodyText"],
        ))

    section("Scientific Interpretation and Limitations")
    for limitation in report.known_limitations:
        story.append(Paragraph("- " + _safe_text(limitation), styles["BodyText"]))
    if not report.known_limitations:
        story.append(Paragraph(
            "No additional source limitations were supplied. "
            "This report does not establish experimental model validation.",
            styles["BodyText"],
        ))
    story.append(Paragraph(
        "Residual thresholds indicate deviations from a selected model only. "
        "They are not confirmed semiconductor defects or industrial diagnoses.",
        styles["BodyText"],
    ))

    section("Reproducibility")
    reproducibility_rows = [("Field", "Value")]
    reproducibility_rows.extend(
        (key, value) for key, value in report.reproducibility.items()
    )
    story.append(_table(reproducibility_rows, [55 * mm, 115 * mm]))

    document.build(
        story,
        onFirstPage=header_footer,
        onLaterPages=header_footer,
    )
    temporary_graph = output.parent / f".{output.stem}_iv.png"
    if temporary_graph.is_file():
        temporary_graph.unlink()
    return output.resolve()
