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


#: Jusqu'à ce nombre de textes, leurs phrases s'effacent par numéro (64 par texte) ; au-delà,
#: seuls les numéros qui existent : la liste dépasserait vite la limite de SQLite.
_PAR_NUMERO = 8


class PhraseIndex:
    """Les phrases de longs textes, rangées sous le numéro du texte : les longs souvenirs, et
    les longues réponses de Jarvis pour l'Historique (`ojarvis.conversations.phrases`)."""

    def __init__(
        self, db: Database, model_id: str, dim: int, *, owner_type: str = "memory_phrase"
    ) -> None:
        self.index = VectorIndex(db, owner_type, model_id, dim)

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
        if len(ids) <= _PAR_NUMERO:
            numeros = [i * PAR_SOUVENIR + rang for i in ids for rang in range(PAR_SOUVENIR)]
        else:
            voulus = set(ids)
            numeros = [o for o in await self.index.owners() if o // PAR_SOUVENIR in voulus]
        await self.index.delete(numeros)

    async def chercher(self, vecteur: Vectors, k: int) -> list[tuple[int, float]]:
        """Les souvenirs dont une phrase est proche, avec la meilleure de leurs phrases."""
        return [(item, score) for item, _, score in await self.chercher_phrases(vecteur, k)]

    async def chercher_phrases(self, vecteur: Vectors, k: int) -> list[tuple[int, int, float]]:
        """Les textes dont une phrase est proche : (texte, rang de sa meilleure phrase, score)."""
        meilleures: dict[int, tuple[float, int]] = {}
        for rowid, score in await self.index.search(vecteur, k * 4):
            item, rang = divmod(rowid, PAR_SOUVENIR)
            if item not in meilleures or score > meilleures[item][0]:
                meilleures[item] = (score, rang)
        ordre = sorted(meilleures.items(), key=lambda kv: -kv[1][0])[:k]
        return [(item, rang, score) for item, (score, rang) in ordre]

    async def indexes(self, ids: list[int]) -> set[int]:
        """Parmi ces souvenirs, ceux qui ont déjà leurs phrases."""
        trouves = await self.index.owners()
        return {o // PAR_SOUVENIR for o in trouves} & set(ids)
