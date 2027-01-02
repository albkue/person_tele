import time

import httpx


def send_message(client: httpx.Client, token: str, chat_id: str, text: str,
                 reply_markup: dict | None = None) -> None:
    """POST sendMessage; raises on failure. One retry on 429 honoring retry_after."""
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML",
               "link_preview_options": {"is_disabled": True}}
    if reply_markup:
        payload["reply_markup"] = reply_markup
    for _ in range(2):
        r = client.post(url, json=payload)
        if r.status_code == 429:
            time.sleep(r.json().get("parameters", {}).get("retry_after", 1))
            continue
        r.raise_for_status()
        return
    raise RuntimeError("Telegram rate limit persisted")
