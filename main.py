import os
import time
import json
import argparse
from pathlib import Path
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

from dotenv import load_dotenv
from openai import OpenAI, OpenAIError

from prompts import SYSTEM_GUIDE, USER_PROMPT_TEMPLATE
from formatter import extract_json_and_table, build_compact_table_from_json
from phone_formatter import build_phone_report_text
from price_utils import fetch_prices
from telegram_utils import send_text_file

# ====== консольные стили ======
RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
RED = "\033[31m"
YELLOW = "\033[33m"
GREEN = "\033[32m"
CYAN = "\033[36m"

def ok(msg: str): print(f"{GREEN}✓{RESET} {msg}")
def warn(msg: str): print(f"{YELLOW}!{RESET} {msg}")
def err(msg: str): print(f"{RED}✗{RESET} {msg}")
def info(msg: str): print(f"{CYAN}i{RESET} {msg}")


def load_env() -> Dict[str, Any]:
    load_dotenv()
    cfg = {
        "OPENAI_API_KEY": os.getenv("OPENAI_API_KEY", "").strip(),
        "OPENAI_MODEL": os.getenv("OPENAI_MODEL", "gpt-4.1-mini").strip(),
        "PROMPT_TEXT": os.getenv("PROMPT_TEXT", "").strip(),
        "TELEGRAM_BOT_TOKEN": os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
        "TELEGRAM_CHAT_ID": os.getenv("TELEGRAM_CHAT_ID", "").strip(),
        "INTERVAL_SECONDS": int(os.getenv("INTERVAL_SECONDS", "600")),
        "TIMEZONE": os.getenv("TIMEZONE", "Europe/Kyiv").strip(),
        "DATA_DIR": os.getenv("DATA_DIR", "./data").strip(),
        "JSONL_FILENAME": os.getenv("JSONL_FILENAME", "analysis_log.jsonl").strip(),
        "TXT_FILENAME": os.getenv("TXT_FILENAME", "last_report.txt").strip(),
        "OUTPUT_STYLE": os.getenv("OUTPUT_STYLE", "phone").strip().lower(),  # phone | table | both
    }
    return cfg


def validate_cfg(cfg: Dict[str, Any], verbose: bool = False) -> Tuple[bool, List[str]]:
    msgs: List[str] = []
    ok_all = True

    # OPENAI
    if not cfg["OPENAI_API_KEY"]:
        ok_all = False
        msgs.append(f"{RED}OPENAI_API_KEY отсутствует в .env{RESET}")
    else:
        msgs.append(f"{GREEN}OPENAI_API_KEY найден{RESET}")

    if not cfg["OPENAI_MODEL"]:
        ok_all = False
        msgs.append(f"{RED}OPENAI_MODEL не задан{RESET}")
    else:
        msgs.append(f"{GREEN}OPENAI_MODEL = {cfg['OPENAI_MODEL']}{RESET}")

    # PROMPT
    if not cfg["PROMPT_TEXT"]:
        ok_all = False
        msgs.append(f"{YELLOW}PROMPT_TEXT пуст. Укажи текст в .env или передай через --prompt{RESET}")
    else:
        preview = (cfg['PROMPT_TEXT'][:80] + '…') if len(cfg['PROMPT_TEXT']) > 80 else cfg['PROMPT_TEXT']
        msgs.append(f"{GREEN}PROMPT_TEXT задан{RESET} {DIM}({preview}){RESET}")

    # Telegram
    if not cfg["TELEGRAM_BOT_TOKEN"]:
        ok_all = False
        msgs.append(f"{RED}TELEGRAM_BOT_TOKEN отсутствует в .env{RESET}")
    else:
        msgs.append(f"{GREEN}TELEGRAM_BOT_TOKEN найден{RESET}")

    if not cfg["TELEGRAM_CHAT_ID"]:
        ok_all = False
        msgs.append(f"{RED}TELEGRAM_CHAT_ID отсутствует в .env{RESET}")
    else:
        msgs.append(f"{GREEN}TELEGRAM_CHAT_ID = {cfg['TELEGRAM_CHAT_ID']}{RESET}")

    # Директории/файлы
    data_dir = Path(cfg["DATA_DIR"])
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        test_file = data_dir / ".write_test.tmp"
        with open(test_file, "w", encoding="utf-8") as f:
            f.write("ok")
        test_file.unlink(missing_ok=True)
        msgs.append(f"{GREEN}Папка DATA_DIR доступна для записи{RESET} ({data_dir})")
    except Exception as e:
        ok_all = False
        msgs.append(f"{RED}Нет доступа к DATA_DIR ({data_dir}): {e}{RESET}")

    # Имена файлов
    if not cfg["JSONL_FILENAME"].lower().endswith(".jsonl"):
        msgs.append(f"{YELLOW}JSONL_FILENAME лучше оканчивать на .jsonl (сейчас: {cfg['JSONL_FILENAME']}){RESET}")
    else:
        msgs.append(f"{GREEN}JSONL_FILENAME ок{RESET}")

    if not cfg["TXT_FILENAME"].lower().endswith(".txt"):
        msgs.append(f"{YELLOW}TXT_FILENAME лучше оканчивать на .txt (сейчас: {cfg['TXT_FILENAME']}){RESET}")
    else:
        msgs.append(f"{GREEN}TXT_FILENAME ок{RESET}")

    if verbose:
        msgs.append(f"{CYAN}Интервал итераций: {cfg['INTERVAL_SECONDS']} сек; TZ: {cfg['TIMEZONE']}; OUTPUT_STYLE={cfg['OUTPUT_STYLE']}{RESET}")

    return ok_all, msgs


def gpt_request(client: OpenAI, model: str, user_text: str) -> str:
    """
    Делает запрос к модели.
    Внимание: gpt-5 / gpt-5-thinking не принимают temperature — не передаём.
    """
    messages = [
        {"role": "system", "content": SYSTEM_GUIDE},
        {"role": "user", "content": USER_PROMPT_TEMPLATE.format(user_text=user_text)},
    ]

    # Если используешь gpt-4(o)/o4 и хочешь temperature — можно добавить ветку.
    completion = client.chat.completions.create(
        model=model,
        messages=messages,
    )
    return completion.choices[0].message.content


def ensure_dirs(path: Path):
    path.mkdir(parents=True, exist_ok=True)


def append_jsonl(filepath: Path, record: Dict[str, Any]) -> None:
    with open(filepath, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False))
        f.write("\n")


def save_txt(filepath: Path, text: str) -> None:
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(text)


def build_header(tz: str) -> str:
    ts_local = datetime.now().strftime("%Y-%m-%d %H:%M")
    return f"[Crypto GPT Bot] Отчёт {ts_local} ({tz})\n"


def one_iteration(client: OpenAI, model: str, user_text: str, data_dir: Path, jsonl_name: str, txt_name: str, tz: str, output_style: str) -> Path:
    """
    Запрос к GPT -> парсинг -> append JSONL -> формирование/отправка .txt
    Возвращает путь к .txt (с таймштампом).
    """
    raw = gpt_request(client, model, user_text)

    try:
        parsed_json, ascii_table = extract_json_and_table(raw)
    except Exception:
        parsed_json, _ = extract_json_and_table(
            raw.replace("<TABLE_BEGIN>", "<TABLE_BEGIN>\n```\n(no table)\n```\n")
        )
        ascii_table = build_compact_table_from_json(parsed_json)

    # JSONL запись
    record = {
        **parsed_json,
        "_meta": {
            "received_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "source": "gpt",
            "model": model,
        },
    }
    ensure_dirs(data_dir)
    jsonl_path = data_dir / jsonl_name
    append_jsonl(jsonl_path, record)

    # Список всех символов для получения цен
    syms = []
    for r in parsed_json.get("longs", []):
        if r.get("pair"):
            syms.append(str(r["pair"]).upper())
    for r in parsed_json.get("shorts", []):
        if r.get("pair"):
            syms.append(str(r["pair"]).upper())
    prices = fetch_prices(syms)

    # Собираем текст отчёта под выбранный стиль
    header = build_header(tz)
    phone_txt = build_phone_report_text(parsed_json, prices, tz)
    final_text: str

    if output_style == "phone":
        final_text = header + phone_txt
    elif output_style == "table":
        final_text = header + ascii_table
    else:  # both
        final_text = header + phone_txt + "\n\n" + ascii_table

    # Сохраняем основной и штампованный файл
    txt_path = data_dir / txt_name
    save_txt(txt_path, final_text)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    stamped = data_dir / f"report_{stamp}.txt"
    save_txt(stamped, final_text)
    return stamped


def main():
    cfg = load_env()

    parser = argparse.ArgumentParser(description="Crypto → GPT → Telegram bot")
    parser.add_argument("--prompt", type=str, default="", help="Переопределить PROMPT_TEXT из .env")
    parser.add_argument("--once", action="store_true", help="Сделать одну итерацию и выйти")
    parser.add_argument("--check", action="store_true", help="Проверить конфигурацию и выйти")
    parser.add_argument("--verbose", action="store_true", help="Более подробный вывод для --check")
    args = parser.parse_args()

    if args.check:
        info("Проверяю конфигурацию (.env, доступ к папкам, базовые параметры)...")
        is_ok, messages = validate_cfg(cfg, verbose=args.verbose)
        for m in messages:
            print(m)
        if not cfg["PROMPT_TEXT"]:
            warn("PROMPT_TEXT пуст. Добавь текст в .env или запусти с --prompt \"...\"")
        if not cfg["OPENAI_API_KEY"]:
            warn("OPENAI_API_KEY отсутствует. Создай ключ на платформе OpenAI и вставь в .env")
        if not cfg["TELEGRAM_BOT_TOKEN"] or not cfg["TELEGRAM_CHAT_ID"]:
            warn("Проверь TELEGRAM_BOT_TOKEN и TELEGRAM_CHAT_ID — без них отчёты не уйдут в Telegram.")
        print()
        if is_ok:
            ok("Готово к запуску! Пример: python main.py --once  или  python main.py")
        else:
            err("Обнаружены проблемы. Исправь замечания выше и повтори --check.")
        return

    user_text = args.prompt.strip() or cfg["PROMPT_TEXT"]

    critical_missing = []
    if not cfg["OPENAI_API_KEY"]:
        critical_missing.append("OPENAI_API_KEY")
    if not cfg["TELEGRAM_BOT_TOKEN"]:
        critical_missing.append("TELEGRAM_BOT_TOKEN")
    if not cfg["TELEGRAM_CHAT_ID"]:
        critical_missing.append("TELEGRAM_CHAT_ID")

    if critical_missing:
        err(f"Отсутствуют обязательные переменные: {', '.join(critical_missing)}")
        info("Подсказка: заполни их в .env, затем запусти: python main.py --check")
        raise SystemExit(2)

    if not user_text:
        warn("PROMPT_TEXT пуст — бот не знает, что спрашивать у GPT.")
        info('Запусти так:  python main.py --once --prompt "Мой текст промпта..."  или заполни PROMPT_TEXT в .env')
        raise SystemExit(2)

    client = OpenAI(api_key=cfg["OPENAI_API_KEY"])
    interval = int(cfg["INTERVAL_SECONDS"])
    data_dir = Path(cfg["DATA_DIR"])

    try:
        while True:
            try:
                txt_file = one_iteration(
                    client=client,
                    model=cfg["OPENAI_MODEL"],
                    user_text=user_text,
                    data_dir=data_dir,
                    jsonl_name=cfg["JSONL_FILENAME"],
                    txt_name=cfg["TXT_FILENAME"],
                    tz=cfg["TIMEZONE"],
                    output_style=cfg["OUTPUT_STYLE"],
                )
                send_text_file(
                    token=cfg["TELEGRAM_BOT_TOKEN"],
                    chat_id=cfg["TELEGRAM_CHAT_ID"],
                    filepath=txt_file,
                    caption="GPT Top altcoins trends",
                )
                ok(f"Отправлен отчёт: {txt_file}")
            except OpenAIError as e:
                err(f"OpenAI ошибка: {e}")
            except Exception as e:
                err(f"Итерация завершилась с ошибкой: {e}")

            if args.once:
                break
            time.sleep(interval)

    except KeyboardInterrupt:
        info("Остановлено пользователем.")


if __name__ == "__main__":
    main()
