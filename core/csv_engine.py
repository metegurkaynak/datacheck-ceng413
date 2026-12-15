"""Small, deterministic CSV checks. No database, AI, or file storage is needed."""
import csv
import hashlib
import io
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation


class CSVValidationError(ValueError):
    pass


@dataclass(frozen=True)
class CSVData:
    headers: tuple
    rows: tuple
    line_numbers: tuple
    sha256: str


def parse_csv(content, *, max_bytes=1048576, max_rows=5000):
    if not content:
        raise CSVValidationError("The file is empty.")
    if len(content) > max_bytes:
        raise CSVValidationError("The file exceeds the 1 MiB upload limit.")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise CSVValidationError("Save the file as UTF-8 CSV and try again.") from exc
    if "\x00" in text:
        raise CSVValidationError("The file contains invalid null characters.")
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    try:
        raw_headers = next(reader, None)
        if not raw_headers:
            raise CSVValidationError("A header row is required.")
        headers = tuple(value.strip() for value in raw_headers)
        if any(not h for h in headers) or len(headers) != len(set(headers)):
            raise CSVValidationError("Column names must be non-empty and unique.")
        rows, line_numbers = [], []
        previous_line = reader.line_num
        for row in reader:
            start_line = previous_line + 1
            previous_line = reader.line_num
            if not row:
                continue
            if len(row) != len(headers):
                raise CSVValidationError(f"Line {start_line} has {len(row)} fields; expected {len(headers)}.")
            if len(rows) >= max_rows:
                raise CSVValidationError(f"The file exceeds the {max_rows:,}-row limit.")
            rows.append(dict(zip(headers, (cell.strip() for cell in row))))
            line_numbers.append(start_line)
    except csv.Error as exc:
        raise CSVValidationError("The CSV format is invalid. Check quoting, field lengths, and commas.") from exc
    if not rows:
        raise CSVValidationError("At least one data row is required.")
    return CSVData(headers, tuple(rows), tuple(line_numbers), hashlib.sha256(content).hexdigest())


NUMBER_PATTERN = re.compile(
    r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\Z"
)


def finite_number(value):
    if not NUMBER_PATTERN.fullmatch(value):
        return None
    try:
        number = Decimal(value)
        return number if number.is_finite() else None
    except InvalidOperation:
        return None


def evaluate_check(data, rule, *, example_limit=20):
    kind, column = rule["type"], rule.get("column", "")
    if kind == "MANUAL":
        return {"status": "NOT_RUN", "message": "Record your manual observation.", "failure_count": 0, "examples": []}
    if kind not in {"REQUIRED", "UNIQUE", "NUMBER", "RANGE"}:
        raise CSVValidationError("Unsupported check type.")
    if column not in data.headers:
        return {"status": "FAILED", "message": f"Column '{column}' was not found.", "failure_count": 1, "examples": []}
    lower = Decimal(rule["lower"]) if rule.get("lower") is not None else None
    upper = Decimal(rule["upper"]) if rule.get("upper") is not None else None
    if kind == "RANGE" and (lower is None and upper is None):
        raise CSVValidationError("A range check needs at least one bound.")
    if kind == "RANGE" and lower is not None and upper is not None and lower > upper:
        raise CSVValidationError("Range bounds are invalid.")
    failures, examples, seen = 0, [], set()
    for row, line_number in zip(data.rows, data.line_numbers):
        value = row[column]
        reason = ""
        if kind == "REQUIRED" and not value:
            reason = "Required value is missing."
        elif kind == "UNIQUE" and value:
            if value in seen:
                reason = "Duplicate value after its first occurrence."
            seen.add(value)
        elif kind in {"NUMBER", "RANGE"}:
            number = finite_number(value)
            if number is None:
                reason = "Not a finite number using a period as the decimal separator."
            elif kind == "RANGE" and ((lower is not None and number < lower) or (upper is not None and number > upper)):
                reason = "Value is outside the inclusive bounds."
        if reason:
            failures += 1
            if len(examples) < example_limit:
                examples.append({"row": line_number, "value": value[:160], "reason": reason})
    message = f"{failures} failing row(s) out of {len(data.rows)}." if failures else f"All {len(data.rows)} rows meet this rule."
    return {"status": "FAILED" if failures else "PASSED", "message": message, "failure_count": failures, "examples": examples}
