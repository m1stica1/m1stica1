"""Local setup for the optional, explicitly selected Telegram receiver."""

import http.client
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CREDENTIALS = ROOT / ".local" / "telegram.env"
LOCAL = "http://telegram-stub:8080"
REAL = "https://api.telegram.org"


def read_settings(path, require_chat=True):
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeError):
        raise ValueError("Create .local/telegram.env first") from None
    data = {}
    for line in lines:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, sep, value = line.partition("=")
        key = key.strip()
        if not sep or key not in {"TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"} or key in data:
            raise ValueError("Expected one line for each Telegram setting")
        data[key] = value.strip()
    token = data.get("TELEGRAM_BOT_TOKEN", "")
    chat = data.get("TELEGRAM_CHAT_ID", "")
    if not re.fullmatch(r"[1-9][0-9]{4,15}:[A-Za-z0-9_-]{20,128}", token):
        raise ValueError("Check TELEGRAM_BOT_TOKEN in .local/telegram.env")
    if require_chat or chat:
        if not re.fullmatch(r"-?[1-9][0-9]{0,15}", chat) or abs(int(chat)) >= 2**52:
            raise ValueError("Expected a numeric TELEGRAM_CHAT_ID")
    return token, chat


def private_chat(updates):
    chats = set()
    for update in updates:
        msg = update.get("message", {})
        chat = msg.get("chat", {})
        if (msg.get("text") == "/start" and chat.get("type") == "private"
                and type(chat.get("id")) is int and chat["id"] > 0
                and msg.get("from", {}).get("id") == chat["id"]
                and "forward_origin" not in msg):
            chats.add(chat["id"])
    if len(chats) != 1 or len(updates) >= 100:
        raise ValueError("Expected one private /start chat. Set TELEGRAM_CHAT_ID manually.")
    return str(chats.pop())


def discover_chat(token):
    # No offset, webhook changes, redirects or logging of token-bearing URLs.
    connection = http.client.HTTPSConnection("api.telegram.org", timeout=12)
    try:
        connection.request("POST", f"/bot{token}/getUpdates", '{"timeout":0,"limit":100}',
                           {"Content-Type": "application/json"})
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError(f"Telegram getUpdates returned HTTP {response.status}")
        raw = response.read(4_000_001)
    except (http.client.HTTPException, OSError):
        raise ValueError("Could not reach the Telegram Bot API") from None
    finally:
        connection.close()
    try:
        result = json.loads(raw)
        if not result["ok"] or not isinstance(result["result"], list):
            raise KeyError
    except (ValueError, KeyError, TypeError):
        raise ValueError("Invalid Telegram getUpdates response") from None
    return private_chat(result["result"])


def setup(path):
    token, chat = read_settings(path, require_chat=False)
    if chat:
        print("A numeric chat ID is already configured. No changes.")
        return
    chat = discover_chat(token)
    if read_settings(path, require_chat=False) != (token, ""):
        raise ValueError("Settings changed while looking up the chat")
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    lines = [line for line in lines if line.partition("=")[0].strip() != "TELEGRAM_CHAT_ID"]
    path.write_text("\n".join([*lines, "TELEGRAM_CHAT_ID=" + chat, ""]), encoding="utf-8")
    print("Saved one private /start chat in .local/telegram.env. No message sent.")


def secret(live=False):
    config = (ROOT / "monitoring/alertmanager.yml").read_text(encoding="utf-8")
    if config.count("api_url: " + LOCAL) != 1 or config.count("telegram_configs:") != 1:
        raise ValueError("Unexpected Telegram configuration")
    if live:
        token, chat = read_settings(CREDENTIALS)
        config = config.replace("api_url: " + LOCAL, "api_url: " + REAL)
    else:
        token, chat = "123456789:local-test-only", "123456789"
    return {"apiVersion": "v1", "kind": "Secret", "metadata": {"name": "alertmanager-config"},
            "type": "Opaque", "stringData": {"alertmanager.yml": config, "bot_token": token,
                                             "chat_id": chat}}


if __name__ == "__main__":
    try:
        setup(CREDENTIALS)
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
