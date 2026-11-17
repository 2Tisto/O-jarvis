"""Les longs souvenirs, phrase par phrase ; un long texte écrit à la main n'est jamais réécrit
par Jarvis ; les consignes de l'utilisateur partent avec chaque message."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from ojarvis.db.engine import Database
from ojarvis.db.migrate import upgrade_to_head
from ojarvis.events.bus import EventBus
from ojarvis.llm.providers.fake import FakeProvider
from ojarvis.memory.embeddings import Kind, Vectors
from ojarvis.memory.phrases import phrases
from ojarvis.memory.store import MemoryRecord, MemoryStore
from ojarvis.services import Services
from ojarvis.systeme1.doutes import Attente, Doute, consignes, pour_extraction
from tests.test_doutes import Scenario, parler

PROFIL = (
    "Octave habite à Lyon depuis deux ans avec sa sœur. Il code en Python tous les jours pour "
    "son travail. Le week-end, il fait du vélo le long du Rhône avec des amis."
)


class Axes:
    """Un axe par sujet : un texte qui mêle les trois est loin de chacun."""

    model_id = "axes"
    dim = 4
    status = "prêt"

    async def embed(self, texts: list[str], kind: Kind) -> Vectors:
        lignes = [
            [float("Lyon" in t), float("Python" in t), float("vélo" in t), 0.1] for t in texts
        ]
        vecteurs = np.array(lignes, np.float32)
        return vecteurs / np.linalg.norm(vecteurs, axis=1, keepdims=True)


def test_only_a_long_memory_is_cut_into_sentences() -> None:
    assert phrases("L'utilisateur habite à Lyon.") == []
    assert phrases(PROFIL) == [
        "Octave habite à Lyon depuis deux ans avec sa sœur.",
        "Il code en Python tous les jours pour son travail.",
        "Le week-end, il fait du vélo le long du Rhône avec des amis.",
    ]


@pytest.fixture
async def memoire(tmp_path: Path) -> MemoryStore:
    upgrade_to_head(tmp_path / "m.db")
    memory = MemoryStore(Database(tmp_path / "m.db"), Axes(), EventBus())
    await memory.start()
    return memory


async def test_a_long_memory_is_found_by_one_of_its_sentences(memoire: MemoryStore) -> None:
    profil, _ = await memoire.add("profil", PROFIL)
    court, _ = await memoire.add("fait", "L'utilisateur aime le vélo.")
    (hit, *_) = await memoire.search("Je vis à Lyon maintenant")
    # Le texte entier ressemble à moitié à tout ; sa phrase sur Lyon, elle, colle.
    assert hit.record.id == profil.id
    assert hit.score > 0.99
    # Modifié, puis effacé : ses phrases suivent.
    await memoire.update(profil.id, content="Octave aime le jazz et le café le matin.")
    apres = {h.record.id: h.score for h in await memoire.search("Je vis à Lyon")}
    assert apres[profil.id] < 0.5  # ses phrases ont suivi le nouveau texte
    await memoire.update(profil.id, content=PROFIL)
    await memoire.delete(profil.id)
    assert {h.record.id for h in await memoire.search("Je vis à Lyon")} <= {court.id}
    assert not await memoire.phrases.index.owners()


def souvenir(contenu: str, source: str) -> MemoryRecord:
    maintenant = datetime.now(UTC)
    return MemoryRecord(7, "profil", contenu, source, 1.0, False, maintenant, maintenant, None, 0)


def test_jarvis_asks_instead_of_rewriting_a_long_text_written_by_hand() -> None:
    a_la_main = souvenir(PROFIL, "manuel")
    (ligne,) = consignes(Doute(a_la_main, "demander"), poser=True)
    assert "page Mémoire" in ligne
    (consigne,) = pour_extraction(Doute(), Attente(a_la_main, "Tu as quitté Lyon ?"))
    assert "ne le remplace jamais" in consigne
    # Un souvenir court, ou appris en conversation, se remplace comme avant.
    court = souvenir("L'utilisateur habite à Lyon.", "manuel")
    assert "page Mémoire" not in consignes(Doute(court, "demander"), poser=True)[0]
    appris = souvenir(PROFIL, "conversation")
    assert "remplace ce souvenir" in pour_extraction(Doute(), Attente(appris, "?"))[0]


def test_the_user_instructions_go_with_every_message(
    client: TestClient, services: Services, llm: dict[str, FakeProvider]
) -> None:
    scenario = Scenario(["D'accord.", "Lima."], [{"faits": []}, {"faits": []}])
    llm["deepseek"]._script = scenario
    parler(client, services, "Bonjour", None)
    assert "Consignes de l'utilisateur" not in scenario.systemes[0]
    reglage = client.patch("/v1/settings", json={"consignes": "Réponds court, une idée à la fois."})
    assert reglage.status_code == 200
    parler(client, services, "Capitale du Pérou ?", None)
    assert "Réponds court, une idée à la fois." in scenario.systemes[1]
