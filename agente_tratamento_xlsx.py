"""Agente local determinístico para tratar planilhas conforme schema_rules.json.

O processamento usa leitura e escrita em fluxo para manter o consumo de memória
baixo mesmo quando o arquivo contém muitas linhas.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable

from sanitizers import load_config, sanitize_record


def _require_openpyxl():
    try:
        from openpyxl import Workbook, load_workbook
        from openpyxl.cell import WriteOnlyCell
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    except ImportError as exc:
        raise SystemExit(
            "Dependência ausente. Execute: pip install -r requirements.txt"
        ) from exc
    return Workbook, load_workbook, WriteOnlyCell, Alignment, Border, Font, PatternFill, Side


def _values(row: Iterable[Any]) -> list[Any]:
    return [cell.value for cell in row]


def _unique_sheet_name(base: str, used: set[str]) -> str:
    candidate = base[:31]
    index = 2
    while candidate in used:
        suffix = f"_{index}"
        candidate = f"{base[:31-len(suffix)]}{suffix}"
        index += 1
    used.add(candidate)
    return candidate


def process_workbook(
    input_path: Path,
    output_path: Path,
    config_path: Path,
    selected_sheet: str | None = None,
) -> dict[str, Any]:
    (
        Workbook,
        load_workbook,
        WriteOnlyCell,
        Alignment,
        Border,
        Font,
        PatternFill,
        Side,
    ) = _require_openpyxl()
    config = load_config(config_path)
    source_book = load_workbook(input_path, read_only=True, data_only=False)
    target_book = Workbook(write_only=True)
    used_names: set[str] = set()
    reports: list[dict[str, Any]] = []
    processed_any = False

    header_fill = PatternFill("solid", fgColor="C00000")
    sanitized_fill = PatternFill("solid", fgColor="1F4E78")
    header_font = Font(color="FFFFFF", bold=True)
    invalid_fill = PatternFill("solid", fgColor="FCE8E6")
    ok_fill = PatternFill("solid", fgColor="E2F0D9")
    thin_gray = Side(style="thin", color="D9E2F3")
    column_widths = {
        "sale_id": 10,
        "sale_date": 18,
        "SaleDateSanitized": 19,
        "customer_name": 22,
        "porsche_model": 25,
        "PorscheModelSanitized": 28,
        "model_year": 20,
        "ModelYearSanitized": 22,
        "sale_price": 20,
        "SalesPriceSanitized": 22,
        "vehicle_mileage": 21,
        "VehicleMileageSanitized": 25,
        "payment_method": 22,
        "PayMethodSanitized": 22,
        "city": 20,
        "CitySanitized": 20,
        "state": 18,
        "StateSanitized": 18,
        "salesperson": 21,
        "delivery_status": 22,
        "DeliveryStatusSanitized": 27,
    }

    for source_sheet in source_book.worksheets:
        rows = source_sheet.iter_rows()
        try:
            first_row = next(rows)
        except StopIteration:
            target_book.create_sheet(_unique_sheet_name(source_sheet.title, used_names))
            continue

        headers = _values(first_row)
        normalized_headers = [str(value).strip() if value is not None else "" for value in headers]
        header_set = set(normalized_headers)
        should_process = set(config["required_columns"]).issubset(header_set)
        if selected_sheet is not None:
            should_process = should_process and source_sheet.title == selected_sheet

        target_sheet = target_book.create_sheet(_unique_sheet_name(source_sheet.title, used_names))
        target_sheet.freeze_panes = "A2"
        target_sheet.sheet_view.showGridLines = False

        if not should_process:
            target_sheet.append(headers)
            for row in rows:
                target_sheet.append(_values(row))
            continue

        processed_any = True
        output_headers: list[str] = []
        for header in normalized_headers:
            output_headers.append(header)
            if header in config["sanitized_columns"]:
                output_headers.append(config["sanitized_columns"][header])
        for index, header in enumerate(output_headers, start=1):
            target_sheet.column_dimensions[_excel_column(index)].width = column_widths.get(header, 18)

        header_cells = []
        sanitized_names = set(config["sanitized_columns"].values())
        for header in output_headers:
            cell = WriteOnlyCell(target_sheet, value=header)
            cell.fill = sanitized_fill if header in sanitized_names else header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = Border(bottom=thin_gray)
            header_cells.append(cell)
        target_sheet.append(header_cells)

        invalid_counts: Counter[str] = Counter()
        row_count = 0
        for row in rows:
            row_count += 1
            raw_values = _values(row)
            record = dict(zip(normalized_headers, raw_values))
            sanitized = sanitize_record(record, config)
            output_cells = []
            for header, raw_value in zip(normalized_headers, raw_values):
                source_cell = WriteOnlyCell(target_sheet, value=raw_value)
                if isinstance(raw_value, (date, datetime)):
                    source_cell.number_format = "m/d/yy"
                output_cells.append(source_cell)
                if header in config["sanitized_columns"]:
                    output_name = config["sanitized_columns"][header]
                    value = sanitized[output_name]
                    cell = WriteOnlyCell(target_sheet, value=value)
                    if output_name == "SalesPriceSanitized" and isinstance(value, (int, float)):
                        cell.number_format = "0.00"
                    elif output_name in {"VehicleMileageSanitized", "ModelYearSanitized"} and isinstance(value, int):
                        cell.number_format = "0"
                    if value == config["invalid_token"]:
                        cell.fill = invalid_fill
                        invalid_counts[output_name] += 1
                    output_cells.append(cell)
            target_sheet.append(output_cells)

        last_column = _excel_column(len(output_headers))
        target_sheet.auto_filter.ref = f"A1:{last_column}{row_count + 1}"
        reports.append(
            {
                "sheet": source_sheet.title,
                "rows": row_count,
                "invalid_counts": dict(invalid_counts),
                "output_columns": len(output_headers),
            }
        )

    if not processed_any:
        requested = f" na aba '{selected_sheet}'" if selected_sheet else ""
        raise ValueError(f"Nenhuma aba compatível com o schema foi encontrada{requested}.")

    quality = target_book.create_sheet(_unique_sheet_name("Controle_Qualidade", used_names))
    quality.sheet_view.showGridLines = False
    for column, width in zip(["A", "B", "C", "D", "E"], [20, 12, 31, 18, 16]):
        quality.column_dimensions[column].width = width
    quality_headers = []
    for value in ["Aba", "Linhas", "Campo sanitizado", "Valores INVALID", "Status"]:
        cell = WriteOnlyCell(quality, value=value)
        cell.fill = sanitized_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
        quality_headers.append(cell)
    quality.append(quality_headers)
    for report in reports:
        for output_name in config["sanitized_columns"].values():
            count = report["invalid_counts"].get(output_name, 0)
            status = "OK" if count == 0 else "REVISAR"
            status_cell = WriteOnlyCell(quality, value=status)
            status_cell.fill = ok_fill if count == 0 else invalid_fill
            status_cell.font = Font(color="006100" if count == 0 else "B91C1C", bold=True)
            quality.append([report["sheet"], report["rows"], output_name, count, status_cell])
    quality.freeze_panes = "A2"
    quality.auto_filter.ref = f"A1:E{1 + len(reports) * len(config['sanitized_columns'])}"

    output_path.parent.mkdir(parents=True, exist_ok=True)
    target_book.save(output_path)
    source_book.close()
    return {"output": str(output_path), "reports": reports}


def _excel_column(number: int) -> str:
    result = ""
    while number:
        number, remainder = divmod(number - 1, 26)
        result = chr(65 + remainder) + result
    return result


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Trata arquivos XLSX de vendas Porsche sem usar IA."
    )
    parser.add_argument("input", type=Path, help="Arquivo XLSX de entrada")
    parser.add_argument("output", type=Path, help="Arquivo XLSX tratado")
    parser.add_argument(
        "--config",
        type=Path,
        default=Path(__file__).with_name("schema_rules.json"),
        help="Arquivo JSON com as regras determinísticas",
    )
    parser.add_argument("--sheet", help="Tratar apenas esta aba; as demais são copiadas")
    parser.add_argument(
        "--report-json",
        type=Path,
        help="Opcional: salvar o relatório de qualidade em JSON",
    )
    args = parser.parse_args()

    if args.input.resolve() == args.output.resolve():
        parser.error("A saída deve ser diferente do arquivo de entrada.")
    if not args.input.exists():
        parser.error(f"Arquivo não encontrado: {args.input}")

    try:
        report = process_workbook(args.input, args.output, args.config, args.sheet)
    except (ValueError, OSError) as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc

    if args.report_json:
        args.report_json.parent.mkdir(parents=True, exist_ok=True)
        with args.report_json.open("w", encoding="utf-8") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
