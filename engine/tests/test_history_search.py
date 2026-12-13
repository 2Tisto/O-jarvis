"""La recherche de l'Historique : les phrases des longues réponses, les mots, le sens."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from ojarvis.conversations.phrases import PhrasesDesReponses, phrase
from ojarvis.conversations.search import BONUS_MOTS, HistorySearch, Piste, classer
from ojarvis.conversations.store import ConversationStore
from ojarvis.db.engine import Database
from ojarvis.db.migrate import upgrade_to_head
from ojarvis.db.models import Conversation
from ojarvis.events.bus import Event
from ojarvis.memory.calibration import calibration
from ojarvis.memory.embeddings import HashEmbedder, Kind, Vectors
from ojarvis.services import Services

DEMANDE = "Comment réussir un poulet rôti ?"
LONGUE = (
    "Voici la méthode complète pour un poulet bien doré.\n"
    "- Sors la volaille du réfrigérateur trente minutes avant.\n"
    "- Préchauffe le four à 210 degrés avant la cuisson.\n"
    "- Arrose la peau avec le jus toutes les vingt minutes.\n"
    "- Laisse reposer la viande dix minutes sous une feuille d'aluminium."
)
FOUR = "Préchauffe le four à 210 degrés avant la cuisson."


class Broken(HashEmbedder):
    """Le modèle de sens n'est pas prêt."""

    async def embed(self, texts: list[str], kind: Kind) -> Vectors:
        raise RuntimeError("modèle absent")


@pytest.fixture
def db(tmp_path: Path) -> Database:
    db_path = tmp_path / "h.db"
    upgrade_to_head(db_path)
    return Database(db_path)


@pytest.fixture
async def conversations(db: Database) -> ConversationStore:
    store = ConversationStore(db, HashEmbedder())
    await store.start()
    return store


@pytest.fixture
def search(db: Database, conversations: ConversationStore) -> HistorySearch:
    return HistorySearch(db, HashEmbedder(), conversations)


async def talk(store: ConversationStore, demande: str, reponse: str) -> tuple[str, int, int]:
    """Une conversation d'un échange, indexé comme après un vrai tour."""
    conversation = await store.create("app")
    user = await store.add_message(conversation.id, "user", demande)
    reply = await store.add_message(conversation.id, "assistant", reponse)
    await store.index_exchange(user, reply)
    await store.phrases.indexer(user.id, demande, reponse)
    return conversation.id, user.id, reply.id


def test_history_threshold_is_above_the_memory_one() -> None:
    """Chaque phrase d'une longue réponse a son vecteur : la meilleure monte plus haut."""
    gemma = calibration("eg2")
    assert gemma.relevance_floor < gemma.history_floor


async def test_only_long_answers_are_indexed_phrase_by_phrase(
    conversations: ConversationStore,
) -> None:
    _, long_id, _ = await talk(conversations, DEMANDE, LONGUE)
    _, short_id, _ = await talk(conversations, "Il fait beau ?", "Oui, du soleil.")
    assert await conversations.phrases.index.indexes([long_id, short_id]) == {long_id}
    assert phrase(LONGUE, 2) == f"- {FOUR}"
    assert phrase(LONGUE, 99) is None


async def test_a_detail_of_a_long_answer_is_found_by_meaning(
    conversations: ConversationStore, search: HistorySearch
) -> None:
    """« gâteau » n'est dans aucun message : seul le sens trouve, par la phrase du four."""
    poulet, _, _ = await talk(conversations, DEMANDE, LONGUE)
    await talk(conversations, "Quel temps demain ?", "Du soleil toute la journée.")
    found = await search.chercher("four cuisson gâteau")
    assert [(t.conversation.id, t.via) for t in found] == [(poulet, "sens")]
    assert found[0].conversation.preview == FOUR
    assert found[0].conversation.message_count == 2


async def test_words_must_all_be_there(
    conversations: ConversationStore, search: HistorySearch
) -> None:
    poulet, _, _ = await talk(conversations, DEMANDE, LONGUE)
    found = await search.chercher("poulet doré")
    assert [(t.conversation.id, t.via) for t in found] == [(poulet, "les deux")]
    assert "poulet" in found[0].conversation.preview
    accents = await search.chercher("rotI REUSSIR")
    assert [t.conversation.id for t in accents] == [poulet]


async def test_an_unrelated_or_too_short_search_finds_nothing(
    conversations: ConversationStore, search: HistorySearch
) -> None:
    await talk(conversations, DEMANDE, LONGUE)
    assert await search.chercher("trottinette électrique") == []
    assert await search.chercher("po") == []
    assert await search.chercher("?") == []


async def test_an_archived_conversation_stays_out(
    db: Database, conversations: ConversationStore, search: HistorySearch
) -> None:
    poulet, _, _ = await talk(conversations, DEMANDE, LONGUE)

    def archive(session: Session) -> None:
        row = session.get(Conversation, poulet)
        assert row is not None
        row.archived = True

    await db.run(archive)
    assert await search.chercher("poulet doré") == []


def test_results_are_ranked_meaning_words_or_both() -> None:
    seuil = 0.74
    retenues = classer(
        {
            "sens": Piste(sens=0.80, passage="la phrase"),
            "mots": Piste(extrait="l'extrait"),
            "deux": Piste(sens=0.76, passage="la phrase", extrait="l'extrait"),
            "faible": Piste(sens=0.70, passage="trop loin"),
        },
        seuil,
    )
    assert retenues == {
        "sens": (0.80, "sens", "la phrase"),
        "mots": (seuil + BONUS_MOTS, "mots", "l'extrait"),
        "deux": (0.76 + BONUS_MOTS, "les deux", "l'extrait"),
    }


async def test_past_long_answers_get_their_phrases_at_start(
    conversations: ConversationStore,
) -> None:
    conversation = await conversations.create("app")
    user = await conversations.add_message(conversation.id, "user", DEMANDE)
    await conversations.add_message(conversation.id, "assistant", LONGUE)
    assert await conversations.index_missing() == 2  # l'échange, puis ses phrases
    assert await conversations.phrases.index.indexes([user.id]) == {user.id}
    assert await conversations.index_missing() == 0


async def test_nothing_is_indexed_while_the_model_is_missing(db: Database) -> None:
    store = ConversationStore(db, HashEmbedder())
    await store.start()
    conversation = await store.create("app")
    user = await store.add_message(conversation.id, "user", DEMANDE)
    await store.add_message(conversation.id, "assistant", LONGUE)
    broken = PhrasesDesReponses(db, Broken())
    assert await broken.indexer(user.id, DEMANDE, LONGUE) is False
    assert await broken.completer() == 0
    assert await broken.index.indexes([user.id]) == set()


async def test_each_finished_long_answer_gets_its_phrases(db: Database) -> None:
    store = ConversationStore(db, HashEmbedder())
    await store.start()
    conversation = await store.create("app")
    lone = await store.add_message(conversation.id, "assistant", LONGUE)  # sans demande
    user = await store.add_message(conversation.id, "user", DEMANDE)
    reply = await store.add_message(conversation.id, "assistant", LONGUE)
    short_user = await store.add_message(conversation.id, "user", "Merci !")
    short = await store.add_message(conversation.id, "assistant", "Avec plaisir.")

    def finished(message_id: object) -> Event:
        payload = {"conversation_id": conversation.id, "message_id": message_id}
        return Event(type="chat.completed", ts=lone.created_at, source="chat", payload=payload)

    for message_id in (lone.id, short.id, 999_999, "pas un id", reply.id):
        await store.phrases.on_completed(finished(message_id))
    indexed = await store.phrases.index.indexes([user.id, short_user.id])
    assert indexed == {user.id}


async def test_deleting_a_conversation_forgets_its_phrases(
    conversations: ConversationStore,
) -> None:
    poulet, _, _ = await talk(conversations, DEMANDE, LONGUE)
    for n in range(5):  # plus de 8 messages : l'effacement passe par les numéros présents
        await conversations.add_message(poulet, "user", f"question {n}")
        await conversations.add_message(poulet, "assistant", f"réponse {n}")
    await talk(conversations, "Encore un poulet ?", LONGUE)
    before = await conversations.phrases.index.index.owners()
    await conversations.delete(poulet)
    after = await conversations.phrases.index.index.owners()
    assert len(after) == len(before) // 2 > 0


def test_the_history_route_searches_by_meaning(client: TestClient, services: Services) -> None:
    async def scenario() -> str:
        store = services.conversations
        conversation = await store.create("app")
        await store.add_message(conversation.id, "user", DEMANDE)
        reply = await store.add_message(conversation.id, "assistant", LONGUE)
        payload = {"conversation_id": conversation.id, "message_id": reply.id, "channel": "app"}
        await services.bus.publish("chat.completed", payload)
        for _ in range(100):  # le bus lance l'abonné à part
            if await store.phrases.index.index.owners():
                break
            await asyncio.sleep(0.01)
        return conversation.id

    poulet = client.portal.call(scenario)  # type: ignore[union-attr]
    found = client.get("/v1/conversations", params={"q": "four cuisson gâteau"}).json()
    assert [(c["id"], c["via"], c["preview"]) for c in found] == [(poulet, "sens", FOUR)]
    listed = client.get("/v1/conversations").json()
    assert listed[0]["via"] is None
