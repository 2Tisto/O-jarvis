"""Vérifie la vraie recherche de l'Historique sur le corpus inventé du banc.

    uv run python tools/history_check.py

Le corpus (history_corpus.py) entre dans une base temporaire par le vrai chemin : chaque
échange est vectorisé, chaque longue réponse découpée en phrases. Puis chaque question passe
par `HistorySearch.chercher`, mots et sens, avec le vrai modèle (EmbeddingGemma 2, sur la
machine) : la bonne conversation sort-elle en tête, et une recherche sans réponse reste-t-elle
vide ? history_bench.py compare des façons de vectoriser ; ce fichier-ci vérifie le code livré.
"""

from __future__ import annotations

import asyncio
import statistics
import tempfile
import time
from pathlib import Path

from history_corpus import CONVERSATIONS, QUESTIONS

from ojarvis.conversations.search import HistorySearch
from ojarvis.conversations.store import ConversationStore
from ojarvis.db.engine import Database
from ojarvis.db.migrate import upgrade_to_head
from ojarvis.memory.embeddings import GEMMA_FOLDER, GemmaEmbedder

MODELS = Path.home() / ".cache/o-jarvis/models"


async def remplir(store: ConversationStore) -> dict[str, str]:
    """Le corpus dans la base, indexé comme après de vrais tours ; rend id → nom."""
    noms: dict[str, str] = {}
    for c in CONVERSATIONS:
        record = await store.create("app", c.titre)
        noms[record.id] = c.id
        for e in c.echanges:
            user = await store.add_message(record.id, "user", e.demande)
            reply = await store.add_message(record.id, "assistant", e.reponse)
            await store.index_exchange(user, reply)
            await store.phrases.indexer(user.id, e.demande, e.reponse)
    return noms


async def main() -> None:
    lecteur = GemmaEmbedder(MODELS / GEMMA_FOLDER)
    await lecteur.ensure()
    with tempfile.TemporaryDirectory() as dossier:
        chemin = Path(dossier) / "historique.db"
        upgrade_to_head(chemin)
        db = Database(chemin)
        store = ConversationStore(db, lecteur)
        await store.start()
        noms = await remplir(store)
        recherche = HistorySearch(db, lecteur, store)
        tete = gardees = vides = 0
        intrus: list[int] = []
        durees: list[float] = []
        print(f"seuil {recherche.seuil} ; ratées et intrus :")
        for q in QUESTIONS:
            debut = time.perf_counter()
            trouvees = await recherche.chercher(q.texte, limit=100)
            durees.append(time.perf_counter() - debut)
            ordre = [noms[t.conversation.id] for t in trouvees]
            autres = [nom for nom in ordre if nom != q.attendue]
            intrus.append(len(autres))
            if q.attendue is None:
                vides += not ordre
            else:
                tete += bool(ordre) and ordre[0] == q.attendue
                gardees += q.attendue in ordre
            if (ordre[:1] != [q.attendue] and q.attendue) or (q.attendue is None and ordre):
                vus = [f"{noms[t.conversation.id]} {t.score} {t.via}" for t in trouvees]
                print(f"   {q.genre:<6} {q.texte} → {', '.join(vus) or 'rien'}")
        avec = sum(1 for q in QUESTIONS if q.attendue)
        print(f"en tête {tete}/{avec}, trouvées {gardees}/{avec}, ", end="")
        print(f"vides {vides}/{len(QUESTIONS) - avec}, intrus par question ", end="")
        ms = 1000 * statistics.median(durees)
        print(f"{statistics.mean(intrus):.2f}, {ms:.0f} ms par recherche")


if __name__ == "__main__":
    asyncio.run(main())
