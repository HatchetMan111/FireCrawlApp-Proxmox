"""Telegram-Benachrichtigung (Bot-API, ohne zusaetzliche Libs via httpx).

Eingerichtet wird in den Einstellungen (Bot-Token von @BotFather +
Chat-ID). Ohne Konfiguration ist send_telegram() ein No-op mit Fehlertext —
der Preis-Check selbst darf daran nie scheitern.
"""

import httpx

from .settings_store import telegram_chat_id, telegram_token


async def send_telegram(
    text: str, token: str | None = None, chat_id: str | None = None
) -> tuple[bool, str]:
    tok = (token or telegram_token() or "").strip()
    chat = (chat_id or telegram_chat_id() or "").strip()
    if not tok or not chat:
        return False, "Telegram nicht konfiguriert (Bot-Token und/oder Chat-ID fehlen)"
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.post(
                f"https://api.telegram.org/bot{tok}/sendMessage",
                json={"chat_id": chat, "text": text},
            )
    except Exception as exc:  # Netzfehler etc. – als Text zurueckmelden, nicht werfen
        return False, f"Telegram: {type(exc).__name__}: {exc}"
    if r.status_code != 200:
        return False, f"Telegram HTTP {r.status_code}: {r.text[:200]}"
    try:
        if r.json().get("ok") is True:
            return True, ""
    except ValueError:
        pass
    return False, f"Telegram: unerwartete Antwort: {r.text[:200]}"
