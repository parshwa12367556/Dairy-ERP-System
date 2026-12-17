import csv
import io
from decimal import Decimal

MAX_REPORT_ROWS = 1000
MAX_EXPORT_BYTES = 2 * 1024 * 1024


def csv_formula_safe(value):
    if value is None:
        return ""
    text = str(value)
    if text.startswith(("=", "+", "-", "@", "\t", "\r", "\n")):
        return "'" + text
    stripped = text.lstrip(" \t\r\n")
    if stripped.startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def csv_response(headers, rows, filename):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\r\n")
    writer.writerow(headers)
    yield stream.getvalue()
    stream.seek(0)
    stream.truncate(0)

    written = len(stream.getvalue()) if stream.getvalue() else 0
    for row in rows:
        writer.writerow([csv_formula_safe(value) for value in row])
        chunk = stream.getvalue()
        written += len(chunk.encode("utf-8"))
        if written > MAX_EXPORT_BYTES:
            raise ValueError("Export exceeds the configured file-size limit")
        yield chunk
        stream.seek(0)
        stream.truncate(0)

    if not rows:
        yield ""


def decimal_text(value):
    if value is None:
        return ""
    if isinstance(value, Decimal):
        return str(value.quantize(Decimal("0.0001")))
    return str(value)
