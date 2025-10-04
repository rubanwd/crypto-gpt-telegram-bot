import json
import re
from typing import Any, Dict, Tuple

JSON_BEGIN = "<JSON_BEGIN>"
JSON_END = "<JSON_END>"
TABLE_BEGIN = "<TABLE_BEGIN>"
TABLE_END = "<TABLE_END>"

json_fenced_re = re.compile(
    r"<JSON_BEGIN>\s*```json\s*(\{.*?\})\s*```\s*<JSON_END>",
    re.DOTALL | re.IGNORECASE,
)

table_fenced_re = re.compile(
    r"<TABLE_BEGIN>\s*```(.*?)```\s*<TABLE_END>",
    re.DOTALL | re.IGNORECASE,
)

def extract_json_and_table(text: str) -> Tuple[Dict[str, Any], str]:
    """Извлекает JSON и ascii-таблицу из ответа модели согласно маркерам."""
    jmatch = json_fenced_re.search(text)
    if not jmatch:
        raise ValueError("Не найден JSON блок между <JSON_BEGIN> ... <JSON_END>")

    tmatch = table_fenced_re.search(text)
    if not tmatch:
        raise ValueError("Не найдена таблица между <TABLE_BEGIN> ... <TABLE_END>")

    raw_json = jmatch.group(1).strip()
    ascii_table = tmatch.group(1).strip()

    try:
        parsed = json.loads(raw_json)
    except json.JSONDecodeError as e:
        raise ValueError(f"JSON не парсится: {e}") from e

    return parsed, ascii_table


def build_compact_table_from_json(j: Dict[str, Any]) -> str:
    """Формирует компактную ASCII-таблицу на случай отсутствия таблицы в ответе."""
    def rows(block, bias_label):
        for r in block:
            yield {
                "pri": int(r.get("priority", 0)),
                "pair": str(r.get("pair", "")),
                "bias": bias_label,
                "entry": f'{r.get("entry_zone_pct_low", 0)}..{r.get("entry_zone_pct_high", 0)}',
                "sl": str(r.get("sl_pct", "")),
                "tp1": str(r.get("tp1_pct", "")),
                "tp2": str(r.get("tp2_pct", "")),
            }

    longs = j.get("longs", [])
    shorts = j.get("shorts", [])

    all_rows = list(rows(longs, "LONG")) + list(rows(shorts, "SHORT"))

    headers = ["Pri", "Pair", "Bias", "Entry%", "SL%", "TP1%", "TP2%"]
    data = [
        [str(r["pri"]), r["pair"], r["bias"], r["entry"], r["sl"], r["tp1"], r["tp2"]]
        for r in all_rows
    ]
    widths = [max(len(h), *(len(row[i]) for row in data)) for i, h in enumerate(headers)] if data else [3,4,4,6,3,4,4]

    def fmt_row(row):
        return " | ".join(c.ljust(widths[i]) for i, c in enumerate(row))

    line = "-+-".join("-" * w for w in widths)
    out = []
    out.append(fmt_row(headers))
    out.append(line)
    for row in data:
        out.append(fmt_row(row))
    return "\n".join(out)
