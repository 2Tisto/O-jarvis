"""Les commandes de Telegram : `/nouveau` (alias `/clear`) et `/historique`.

- `/nouveau` : le message suivant démarre une nouvelle conversation ; l'ancienne reste
  dans Historique, dans l'app.
- `/historique` : les dernières conversations en boutons (`conv:<id>`). Un appui reprend
  celle choisie et rappelle ses derniers messages.

Le bot (`bot.py`) reconnaît la commande et garde la conversation courante ; ce module
fait le reste, avec les envois du bot.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from ojarvis.conversations.store import ConversationRecord, ConversationStore
from ojarvis.core.logs import get_logger
from ojarvis.core.text import plain_text

log = get_logger(__name__)

#: Commandes du menu de Telegram (bouton « / » de l'application).
COMMANDS: tuple[dict[str, str], ...] = (
    {"command": "nouveau", "description": "Démarrer une nouvelle conversation"},
    {"command": "historique", "description": "Reprendre une ancienne conversation"},
    {"command": "clear", "description": "Démarrer une nouvelle conversation"},
)
#: Les noms que le bot reconnaît : `clear` est un alias de `nouveau`.
NAMES = frozenset(command["command"] for command in COMMANDS)
#: Nombre de conversations proposées par `/historique`.
HISTORY_LIMIT = 10
#: Messages rappelés quand une conversation est reprise depuis Telegram.
RECALL_LIMIT = 6
PREVIEW_CHARS = 300
_CHANNELS_FR = {"telegram": "Telegram", "app": "l'app"}
_UNAVAILABLE = "Je ne peux pas consulter l'historique depuis Telegram pour le moment."

#: `TelegramService._call` : une méthode de l'API de Telegram.
Call = Callable[..., Awaitable[Any]]
#: `TelegramService._send` : un texte vers une discussion, découpé si besoin.
Send = Callable[[int | None, str], Awaitable[None]]


def command_name(text: str) -> str | None:
    """Le nom d'une commande tapée (`/nouveau`, `/clear@MonBot …`), ou None."""
    if not text.startswith("/"):
        return None
    name = text.split(None, 1)[0][1:].split("@", 1)[0].strip().lower()
    return name or None


def _preview(text: str) -> str:
    flat = plain_text(text)
    return flat if len(flat) <= PREVIEW_CHARS else flat[: PREVIEW_CHARS - 1] + "…"


def _history_label(record: ConversationRecord) -> str:
    title = " ".join(record.title.split())[:40] or "Sans titre"
    day = record.updated_at.astimezone().strftime("%d/%m %H:%M")
    return f"{title} · {day} · {_CHANNELS_FR.get(record.channel, record.channel)}"


async def _recall(conversations: ConversationStore, conversation_id: str) -> str:
    rows = await conversations.messages(conversation_id, limit=RECALL_LIMIT)
    lines = [
        f"{'Toi' if row.role == 'user' else 'Jarvis'} : {_preview(row.content)}"
        for row in rows
        if row.role in ("user", "assistant") and row.content.strip()
    ]
    if not lines:
        return "Conversation reprise, mais elle ne contient encore aucun message."
    return "Tes derniers messages dans cette conversation :\n\n" + "\n\n".join(lines)


class TelegramCommands:
    """Les commandes, avec les envois du bot (`call`, `send`)."""

    def __init__(self, conversations: ConversationStore | None, call: Call, send: Send) -> None:
        self._conversations = conversations
        self._call = call
        self._send = send

    async def register(self) -> None:
        """Les commandes dans le menu de Telegram. Un échec ne coupe pas la boucle du
        bot : on réessaiera à la prochaine reconnexion."""
        try:
            await self._call("setMyCommands", commands=list(COMMANDS))
        except ConnectionError:
            log.warning("telegram_commands_failed")

    async def new_conversation(self, chat_id: int) -> None:
        """`/nouveau` et `/clear` : le bot oublie la conversation courante, ceci le dit."""
        await self._send(
            chat_id,
            "Nouvelle conversation : envoie ton prochain message pour repartir de zéro. "
            "L'ancienne reste dans Historique, dans l'app.",
        )

    async def history(self, chat_id: int) -> None:
        """`/historique` : les dernières conversations en boutons."""
        if self._conversations is None:
            await self._send(chat_id, _UNAVAILABLE)
            return
        rows = await self._conversations.recent(limit=HISTORY_LIMIT)
        if not rows:
            await self._send(
                chat_id, "Aucune conversation pour l'instant. Envoie-moi un message pour démarrer."
            )
            return
        await self._call(
            "sendMessage",
            chat_id=chat_id,
            text="Tes dernières conversations — touche celle que tu veux reprendre :",
            reply_markup={
                "inline_keyboard": [
                    [{"text": _history_label(row), "callback_data": f"conv:{row.id}"}]
                    for row in rows
                ]
            },
        )

    async def resume(self, conversation_id: str, chat_id: int | None) -> tuple[str, str | None]:
        """Un bouton d'historique : la réponse du bouton, et la conversation que le bot
        reprend (None sans historique). Lève `NotFoundError` si elle a disparu."""
        if self._conversations is None:
            return _UNAVAILABLE, None
        record = await self._conversations.get(conversation_id)
        if chat_id is not None:
            # Le rappel est un plus : s'il ne part pas, la conversation est quand même
            # reprise et le bouton reçoit sa réponse, au lieu de couper la boucle 30 s.
            try:
                await self._send(chat_id, await _recall(self._conversations, record.id))
            except ConnectionError as exc:
                log.warning("telegram_recall_failed", error=type(exc).__name__)
        return f"Conversation reprise : « {record.title} ».", record.id
