"""Banc d'essai : retrouver une conversation de l'Historique par le sens.

    uv run python tools/history_bench.py                      # le résumé
    uv run python tools/history_bench.py --detail "échange"   # question par question

Des conversations et des questions inventées (history_corpus.py) dont on connaît la bonne
réponse. Chaque façon de vectoriser une conversation est notée par le vrai modèle de sens
(EmbeddingGemma 2, sur la machine : aucun texte ne la quitte). La bonne conversation sort-elle
en tête, avec quel score, et jusqu'où montent les autres ? Le seuil se règle sur ces mesures.
"""

from __future__ import annotations

import argparse
import asyncio
import statistics
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import numpy.typing as npt
from history_corpus import CONVERSATIONS, QUESTIONS, Conversation, Question

from ojarvis.memory.embeddings import GEMMA_FOLDER, GemmaEmbedder, Kind
from ojarvis.memory.phrases import phrases

MODELS = Path.home() / ".cache/o-jarvis/models"
#: La coupe de l'index des échanges (ConversationStore.index_exchange).
COUPE = 2000
SEUILS = [round(0.60 + 0.02 * i, 2) for i in range(13)]
INDEX = {c.id: i for i, c in enumerate(CONVERSATIONS)}

Scores = npt.NDArray[np.float64]


def morceaux(reponse: str) -> list[str]:
    """Les phrases d'une longue réponse, coupées comme les longs souvenirs ; la réponse entière
    si elle est courte."""
    return phrases(reponse) or [reponse]


@dataclass(frozen=True)
class Facon:
    """Une façon de vectoriser une conversation : ses textes, et le préfixe du modèle."""

    nom: str
    kind: Kind
    textes: Callable[[Conversation], list[str]]


FACONS: tuple[Facon, ...] = (
    Facon(
        "échange",
        "passage",
        lambda c: [f"{e.demande}\n{e.reponse}"[:COUPE] for e in c.echanges],
    ),
    Facon("demande (q)", "query", lambda c: [e.demande[:1000] for e in c.echanges]),
    Facon("demande (p)", "passage", lambda c: [e.demande for e in c.echanges]),
    Facon("titre", "passage", lambda c: [c.titre]),
    Facon(
        "phrases",
        "passage",
        lambda c: [t for e in c.echanges for t in (e.demande, *morceaux(e.reponse))],
    ),
    Facon(
        "demande+phrase",
        "passage",
        lambda c: [f"{e.demande}\n{m}" for e in c.echanges for m in morceaux(e.reponse)],
    ),
)
#: Des façons combinées : par conversation, le meilleur score de chacune.
MELANGES: tuple[tuple[str, ...], ...] = (
    ("échange", "titre"),
    ("échange", "demande (q)"),
    ("phrases", "titre"),
    ("demande+phrase", "titre"),
    ("échange", "demande+phrase"),
)


@dataclass(frozen=True)
class Mesure:
    nom: str
    vecteurs: int
    ms_par_texte: float
    #: Le score de chaque conversation (colonnes) pour chaque question (lignes).
    scores: Scores


@dataclass(frozen=True)
class Ligne:
    question: Question
    #: Le rang de la bonne conversation (1 : en tête) et son score ; None sans bonne réponse.
    rang: int | None
    bon: float | None
    #: La meilleure des autres conversations, et son score.
    intrus: str
    autre: float


async def mesurer(facon: Facon, questions: npt.NDArray[np.float32]) -> Mesure:
    textes: list[str] = []
    proprietaire: list[int] = []
    for i, c in enumerate(CONVERSATIONS):
        for t in facon.textes(c):
            textes.append(t)
            proprietaire.append(i)
    # Un lecteur neuf, sans textes déjà lus en mémoire : le temps mesuré est honnête.
    lecteur = GemmaEmbedder(MODELS / GEMMA_FOLDER)
    await lecteur.ensure()
    debut = time.perf_counter()
    vecteurs = await lecteur.embed(textes, facon.kind)
    duree = time.perf_counter() - debut
    proches = np.asarray(questions @ vecteurs.T, dtype=np.float64)
    scores = np.full((len(QUESTIONS), len(CONVERSATIONS)), -1.0, dtype=np.float64)
    for colonne, i in enumerate(proprietaire):
        scores[:, i] = np.maximum(scores[:, i], proches[:, colonne])
    return Mesure(facon.nom, len(textes), 1000 * duree / len(textes), scores)


def melanger(mesures: dict[str, Mesure], noms: tuple[str, ...]) -> Mesure:
    scores = np.asarray(mesures[noms[0]].scores, dtype=np.float64)
    for nom in noms[1:]:
        scores = np.asarray(np.maximum(scores, mesures[nom].scores), dtype=np.float64)
    vecteurs = sum(mesures[n].vecteurs for n in noms)
    return Mesure(" + ".join(noms), vecteurs, 0.0, scores)


def lignes(scores: Scores) -> list[Ligne]:
    result: list[Ligne] = []
    for qi, question in enumerate(QUESTIONS):
        rangee = scores[qi]
        ordre = [int(i) for i in np.argsort(-rangee)]
        if question.attendue is None:
            top = ordre[0]
            result.append(Ligne(question, None, None, CONVERSATIONS[top].id, float(rangee[top])))
            continue
        bonne = INDEX[question.attendue]
        autre = next(i for i in ordre if i != bonne)
        result.append(
            Ligne(
                question,
                ordre.index(bonne) + 1,
                float(rangee[bonne]),
                CONVERSATIONS[autre].id,
                float(rangee[autre]),
            )
        )
    return result


def virgule(x: float) -> str:
    return f"{x:.2f}".replace(".", ",")


def trois(valeurs: list[float], bas: bool) -> str:
    """Médiane, décile du côté qui compte (le 1er pour les bonnes, le 9e pour les autres),
    extrême."""
    decile = float(np.quantile(np.array(valeurs), 0.1 if bas else 0.9))
    extreme = min(valeurs) if bas else max(valeurs)
    return " / ".join(virgule(v) for v in (statistics.median(valeurs), decile, extreme))


def bilan(mesure: Mesure) -> None:
    tout = lignes(mesure.scores)
    avec = [ligne for ligne in tout if ligne.rang is not None]
    vides = [ligne for ligne in tout if ligne.rang is None]
    temps = f", {mesure.ms_par_texte:.0f} ms par texte" if mesure.ms_par_texte else ""
    print(f"\n── {mesure.nom} : {mesure.vecteurs} vecteurs{temps}")
    genres = []
    for genre in ("sens", "detail", "mots"):
        du_genre = [ligne for ligne in avec if ligne.question.genre == genre]
        tete = sum(1 for ligne in du_genre if ligne.rang == 1)
        genres.append(f"{genre} {tete}/{len(du_genre)}")
    tete = sum(1 for ligne in avec if ligne.rang == 1)
    podium = sum(1 for ligne in avec if ligne.rang is not None and ligne.rang <= 3)
    print(f"   en tête {tete}/{len(avec)} ({', '.join(genres)}) ; 3 premiers {podium}/{len(avec)}")
    bons = [ligne.bon for ligne in avec if ligne.bon is not None]
    autres = [ligne.autre for ligne in tout]
    print(f"   bonnes (médiane / 1er décile / min) : {trois(bons, bas=True)}")
    print(f"   autres (médiane / 9e décile / max)  : {trois(autres, bas=False)}")
    frequents = Counter(ligne.intrus for ligne in tout).most_common(4)
    print("   intrus fréquents : " + ", ".join(f"{n} ×{k}" for n, k in frequents))
    print("   seuil  gardées  vides  intrus par question")
    for seuil in SEUILS:
        gardees = sum(1 for b in bons if b >= seuil)
        rien = sum(1 for ligne in vides if ligne.autre < seuil)
        bonnes = [INDEX[q.attendue] if q.attendue else -1 for q in QUESTIONS]
        intrus = [
            sum(1 for j, s in enumerate(rangee) if s >= seuil and j != bonnes[qi])
            for qi, rangee in enumerate(mesure.scores)
        ]
        print(
            f"   {virgule(seuil)}   {gardees:>2}/{len(bons)}    {rien:>2}/{len(vides)}"
            f"   {virgule(statistics.mean(intrus))}"
        )


def detail(mesure: Mesure) -> None:
    print(f"\n── {mesure.nom}, question par question (rang, bon score, meilleur intrus)")
    for ligne in lignes(mesure.scores):
        rang = f"{ligne.rang:>2}" if ligne.rang is not None else " -"
        bon = virgule(ligne.bon) if ligne.bon is not None else "    "
        print(
            f"   {ligne.question.genre:<6} {rang} {bon}  {ligne.intrus:<12} "
            f"{virgule(ligne.autre)}  {ligne.question.texte}"
        )


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--detail", action="append", default=[], help="une façon à détailler")
    args = parser.parse_args()
    longs = [
        c.id for c in CONVERSATIONS for e in c.echanges if len(f"{e.demande}\n{e.reponse}") > COUPE
    ]
    print(f"{len(CONVERSATIONS)} conversations, {len(QUESTIONS)} questions ; ", end="")
    print(f"échanges coupés à {COUPE} caractères : {', '.join(longs) or 'aucun'}")
    lecteur = GemmaEmbedder(MODELS / GEMMA_FOLDER)
    await lecteur.ensure()
    questions = await lecteur.embed([q.texte for q in QUESTIONS], "query")
    mesures: dict[str, Mesure] = {}
    for facon in FACONS:
        mesures[facon.nom] = await mesurer(facon, questions)
    for noms in MELANGES:
        mesures[" + ".join(noms)] = melanger(mesures, noms)
    for mesure in mesures.values():
        bilan(mesure)
    for nom in args.detail:
        detail(mesures[nom])


if __name__ == "__main__":
    asyncio.run(main())
