import os
import requests
from typing import Optional

def send_text_file(token: str, chat_id: str, filepath: str, caption: Optional[str] = None) -> None:
    """Отправляет .txt как документ в чат/канал/личку."""
    url = f"https://api.telegram.org/bot{token}/sendDocument"
    with open(filepath, "rb") as f:
        files = {"document": (os.path.basename(filepath), f, "text/plain; charset=utf-8")}
        data = {"chat_id": chat_id}
        if caption:
            data["caption"] = caption
        r = requests.post(url, data=data, files=files, timeout=30)
        r.raise_for_status()


def send_message(token: str, chat_id: str, text: str) -> None:
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    r = requests.post(url, json={"chat_id": chat_id, "text": text}, timeout=15)
    r.raise_for_status()
