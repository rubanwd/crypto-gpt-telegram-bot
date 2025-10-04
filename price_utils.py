# price_utils.py
import os
import time
import requests
from typing import Dict, Iterable

BINANCE_BASE = os.getenv("BINANCE_BASE", "https://api.binance.com")

def _fetch_price(symbol: str, session: requests.Session, timeout: float = 10.0) -> float:
    """
    Текущая цена на Binance по символу, например 'SOLUSDT'.
    Возвращает float или бросает исключение при ошибке.
    """
    url = f"{BINANCE_BASE}/api/v3/ticker/price"
    r = session.get(url, params={"symbol": symbol}, timeout=timeout)
    r.raise_for_status()
    data = r.json()
    return float(data["price"])

def fetch_prices(symbols: Iterable[str]) -> Dict[str, float]:
    """
    Получает цены для набора символов. Ошибки по одному символу не валят всю функцию —
    такие пары просто пропускаем (вернется без них).
    """
    out: Dict[str, float] = {}
    uniq = list({s.upper().strip(): None for s in symbols}.keys())
    with requests.Session() as s:
        for sym in uniq:
            try:
                out[sym] = _fetch_price(sym, s)
            except Exception:
                # Можно залогировать/раскомментировать print при необходимости:
                # print(f"[WARN] Не удалось получить цену для {sym}")
                continue
            # небольшая пауза на всякий случай, чтобы не ловить rate limit
            time.sleep(0.05)
    return out
