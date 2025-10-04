# phone_formatter.py
from typing import Dict, Any, List

def _pct_to_price(price: float, pct: float) -> float:
    """
    Конвертирует процент в цену: price * (1 + pct/100).
    Пример: pct=-3.0 → цена ниже на 3%.
    """
    return price * (1.0 + (pct / 100.0))

def _fmt_pct(p: float) -> str:
    # Всегда со знаком, одно десятичное
    return f"{p:+.1f}%"

def _fmt_price(x: float) -> str:
    # Три знака после запятой
    return f"{x:.3f}"

def _format_block(rows: List[dict], bias: str, prices: Dict[str, float]) -> str:
    """
    Формирует мобильный список для LONG или SHORT.
    rows — список словарей из JSON (каждый с полями pair, priority, entry_zone_pct_low/high, sl_pct, tp1_pct, tp2_pct).
    """
    lines: List[str] = []
    for r in sorted(rows, key=lambda z: int(z.get("priority", 0))):
        pair = str(r.get("pair", "")).upper()
        pri = int(r.get("priority", 0))
        p = prices.get(pair)

        el = float(r.get("entry_zone_pct_low", 0))
        eh = float(r.get("entry_zone_pct_high", 0))
        sl = float(r.get("sl_pct", 0))
        tp1 = float(r.get("tp1_pct", 0))
        tp2 = float(r.get("tp2_pct", 0))

        lines.append(f"{pri}) {pair} — {bias}")

        if p is None:
            lines.append("   Price: n/a (нет котировки)")
            lines.append(f"   Entry: {_fmt_pct(el)}..{_fmt_pct(eh)}")
            lines.append(f"   SL:    {_fmt_pct(sl)}")
            lines.append(f"   TP1/TP2: {_fmt_pct(tp1)} / {_fmt_pct(tp2)}")
        else:
            price_now = _fmt_price(p)
            entry_low_price  = _fmt_price(_pct_to_price(p, el))
            entry_high_price = _fmt_price(_pct_to_price(p, eh))
            sl_price  = _fmt_price(_pct_to_price(p, sl))
            tp1_price = _fmt_price(_pct_to_price(p, tp1))
            tp2_price = _fmt_price(_pct_to_price(p, tp2))

            lines.append(f"   Price: {price_now}")
            lines.append(f"   Entry: {_fmt_pct(el)}..{_fmt_pct(eh)} → {entry_low_price}..{entry_high_price}")
            lines.append(f"   SL:    {_fmt_pct(sl)} → {sl_price}")
            lines.append(f"   TP1/TP2: {_fmt_pct(tp1)} / {_fmt_pct(tp2)} → {tp1_price} / {tp2_price}")

        # Можно добавить краткое обоснование/уровни, если хочешь:
        # rationale = (r.get("rationale") or "")[:120]
        # if rationale:
        #     lines.append(f"   Note: {rationale}")

    return "\n".join(lines)

def build_phone_report_text(j: Dict[str, Any], prices: Dict[str, float], tz: str) -> str:
    """
    Итоговый мобильный отчёт. Возвращает текст без заголовка (его добавляет main.py).
    """
    longs = j.get("longs", [])
    shorts = j.get("shorts", [])
    out: List[str] = []
    if longs:
        out.append("LONGS")
        out.append(_format_block(longs, "LONG", prices))
    if shorts:
        if out:
            out.append("")  # пустая строка-разделитель
        out.append("SHORTS")
        out.append(_format_block(shorts, "SHORT", prices))
    return "\n".join(out)
