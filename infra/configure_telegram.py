"""One-time local Telegram setup. Never paste a bot token into a shell command."""
from __future__ import annotations

import getpass
import json
import os
from pathlib import Path
import urllib.request

from jaes_jobs import STATE


def main() -> None:
    token = getpass.getpass("Token do BotFather (entrada oculta): ").strip()
    if not token or ":" not in token:
        raise SystemExit("Token inválido")
    request = urllib.request.Request(f"https://api.telegram.org/bot{token}/getUpdates")
    try:
        with urllib.request.urlopen(request, timeout=15) as r:
            updates = json.load(r)
    except Exception as exc:
        raise SystemExit(f"Telegram indisponível: {type(exc).__name__}") from None
    chats = {str(item["message"]["chat"]["id"]) for item in updates.get("result", []) if "message" in item}
    if not chats:
        raise SystemExit("Envie /start ao bot em uma conversa privada e execute novamente. Se outro processo usar webhook, getUpdates não funcionará.")
    print("Chat IDs observados após /start:", ", ".join(sorted(chats)))
    chat_id = input("Chat ID destinatário: ").strip()
    if chat_id not in chats:
        raise SystemExit("Escolha um Chat ID da lista.")
    STATE.mkdir(parents=True, exist_ok=True)
    path = STATE / "telegram.json"
    if path.exists():
        raise SystemExit("Arquivo já existe; remova-o manualmente após revisar antes de trocar o token.")
    with path.open("x", encoding="utf-8") as f:
        json.dump({"token": token, "chat_id": chat_id}, f)
    if os.name != "nt":
        path.chmod(0o600)
    print(f"Gravado em {path}. Restrinja leitura ao usuário do worker; nunca faça commit.")


if __name__ == "__main__":
    main()
