# Crypto GPT → Telegram Bot

Готовый минимальный бот:
- шлёт промпт в GPT,
- получает ответ из **двух блоков** (JSON и ASCII-таблица),
- добавляет JSON в `data/analysis_log.jsonl` (каждая итерация — новая строка),
- формирует `.txt` с таблицей и отправляет в Telegram.

## Быстрый старт

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt

# Скопируй .env.example -> .env и заполни ключи/токены
python main.py --check        # диагностика
python main.py --once         # одна итерация
python main.py                # циклический режим
```

### .env

- `OPENAI_API_KEY` — секретный ключ OpenAI
- `OPENAI_MODEL` — модель, напр. `gpt-4.1-mini`
- `PROMPT_TEXT` — текст промпта (можно переопределить `--prompt`)
- `TELEGRAM_BOT_TOKEN` — токен бота
- `TELEGRAM_CHAT_ID` — id канала/чата/лички (для каналов начинается с `-100`)
- `INTERVAL_SECONDS` — периодичность итераций
- `DATA_DIR`, `JSONL_FILENAME`, `TXT_FILENAME` — пути/имена файлов

## Формат ответа модели

Модель должна вернуть **строго** два блока:

```
<JSON_BEGIN>
```json
{ ... }
```
<JSON_END>

<TABLE_BEGIN>
```
Pri | Pair | Bias | Entry% | SL% | TP1% | TP2%
...
```
<TABLE_END>
```

Если таблица отсутствует — бот построит её из JSON сам.
