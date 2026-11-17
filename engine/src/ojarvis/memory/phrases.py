"""Les longs souvenirs, phrase par phrase.

Un seul vecteur pour un texte qui mêle dix faits ne ressemble vraiment à aucun d'eux. Le
11/11/2026, un profil écrit à la main (155 mots) sortait à 0,66 face à un message sur sa ville,
sous le seuil de pertinence (0,69), quand un fait court équivalent sortait à 0,71. Chaque
phrase d'un long souvenir a donc aussi son vecteur, et la recherche garde la meilleure.
"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable

from ojarvis.db.engine import Database
from ojarvis.memory.embeddings import Vectors
from ojarvis.memory.vectors import VectorIndex

#: Au-delà de ce nombre de mots, un souvenir est aussi indexé phrase par phrase.
LONG = 25
#: Phrases gardées au plus par souvenir : une phrase porte le numéro souvenir × 64 + rang.
PAR_SOUVENIR = 64

_COUPE = re.compile(r"(?<=[.!?…;])\s+|\s+[—–]\s+|\n+")


def phrases(texte: str) -> list[str]:
    """Les phrases d'un long souvenir ; aucune pour un souvenir court."""
    if len(texte.split()) <= LONG:
        return []
    morceaux = [m.strip() for m in _COUPE.split(texte) if m and len(m.split()) >= 3]
    return morceaux[:PAR_SOUVENIR] if len(morceaux) >= 2 else []


class PhraseIndex:
    def __init__(self, db: Database, model_id: str, dim: int) -> None:
        self.index = VectorIndex(db, "memory_phrase", model_id, dim)

    async def ensure(self) -> None:
        await self.index.ensure()

    async def indexer(
        self,
        item_id: int,
        contenu: str,
        lire: Callable[[list[str]], Awaitable[Vectors | None]],
    ) -> None:
        """Refait les vecteurs des phrases d'un souvenir (aucun s'il est court)."""
        await self.oublier([item_id])
        morceaux = phrases(contenu)
        if not morceaux:
            return
        vecteurs = await lire(morceaux)
        if vecteurs is None:
            return
        for rang, vecteur in enumerate(vecteurs):
            await self.index.upsert(item_id * PAR_SOUVENIR + rang, vecteur)

    async def oublier(self, ids: list[int]) -> None:
        await self.index.delete(
            [i * PAR_SOUVENIR + rang for i in ids for rang in range(PAR_SOUVENIR)]
        )

    async def chercher(self, vecteur: Vectors, k: int) -> list[tuple[int, float]]:
        """Les souvenirs dont une phrase est proche, avec la meilleure de leurs phrases."""
        meilleurs: dict[int, float] = {}
        for rowid, score in await self.index.search(vecteur, k * 4):
            item = rowid // PAR_SOUVENIR
            meilleurs[item] = max(meilleurs.get(item, score), score)
        return sorted(meilleurs.items(), key=lambda kv: -kv[1])[:k]

    async def indexes(self, ids: list[int]) -> set[int]:
        """Parmi ces souvenirs, ceux qui ont déjà leurs phrases."""
        trouves = await self.index.owners()
        return {o // PAR_SOUVENIR for o in trouves} & set(ids)
