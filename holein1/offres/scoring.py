"""Score local et déterministe d'une offre selon profil.yaml, sans appel à une IA.

Chaque point gagné ou perdu laisse une raison lisible, affichée à côté de l'offre.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

from holein1.offres.modele import Offre
from holein1.offres.texte import DEPARTEMENTS_IDF, departement, normaliser

RACINE = Path(__file__).resolve().parents[2]


@dataclass
class Profil:
    brut: dict

    @property
    def requetes(self) -> list[str]:
        return self.brut["requetes"]

    @property
    def seuil(self) -> int:
        return int(self.brut.get("seuil", 45))


def charger_profil(chemin: Path | None = None) -> Profil:
    with open(chemin or RACINE / "profil.yaml", encoding="utf-8") as f:
        return Profil(yaml.safe_load(f))


@lru_cache(maxsize=512)
def _motif(terme: str) -> re.Pattern:
    t = re.escape(normaliser(terme))
    return re.compile(rf"(?<![a-z0-9]){t}(?![a-z0-9])")


def trouves(termes: list[str], texte: str) -> list[str]:
    return [t for t in termes if _motif(t).search(texte)]


def experience_demandee(texte: str) -> int | None:
    """Plus petit nombre d'années d'expérience exigé, s'il est écrit : « 3 ans d'expérience », « 2 à 5 ans »…"""
    candidats = []
    for m in re.finditer(r"(\d{1,2})\s*(?:a|-|/)?\s*(\d{1,2})?\s*\+?\s*ans? (?:minimum )?(?:d'|d |de |en )?(?:experience|exp\b)", texte):
        candidats.append(int(m.group(1)))
    for m in re.finditer(r"(?:minimum|au moins) (\d{1,2}) ans", texte):
        candidats.append(int(m.group(1)))
    candidats = [c for c in candidats if c <= 20]
    return min(candidats) if candidats else None


def scorer(offre: Offre, profil: Profil, titre_seulement: bool = False) -> Offre:
    p = profil.brut
    titre = normaliser(offre.titre)
    desc = "" if titre_seulement else normaliser(offre.description)
    score, raisons = 0, []

    exclus = trouves(p.get("exclusions", []), titre)
    if exclus:
        offre.score, offre.raisons = 0, [f"écartée : « {exclus[0]} » dans le titre"]
        return offre

    dom = p["domaine"]
    coeur_t = trouves(dom["coeur"]["termes"], titre)
    if coeur_t:
        score += dom["coeur"]["titre"]
        raisons.append("cyber dans le titre")
    elif trouves(dom["coeur"]["termes"], desc):
        score += dom["coeur"]["description"]
        raisons.append("cyber dans la description")

    fav_t = trouves(dom["favoris"]["termes"], titre)
    ann_t = trouves(dom["annexes"]["termes"], titre)
    if fav_t:
        score += dom["favoris"]["titre"]
        raisons.append(f"{', '.join(fav_t[:2])} dans le titre")
    elif ann_t:
        score += dom["annexes"]["titre"]
        raisons.append(f"{', '.join(ann_t[:2])} dans le titre")
    themes = dom["favoris"]["termes"] + dom["annexes"]["termes"]
    fav_d = [t for t in trouves(themes, desc) if t not in fav_t + ann_t]
    if fav_d:
        score += dom["favoris"]["description"] * min(3, len(fav_d))
        raisons.append(f"parle de {', '.join(fav_d[:3])}")

    if trouves(dom["it"]["termes"], titre):
        score += dom["it"]["titre"]
        raisons.append("poste IT")
    elif trouves(dom["it"]["termes"], desc):
        score += dom["it"]["description"]

    malus = p.get("malus_titre", {})
    m = trouves(malus.get("termes", []), titre)
    if m:
        score += malus["points"]
        raisons.append(f"profil {m[0]}, moins ton cœur de cible")

    niv = p["niveau"]
    if trouves(niv["bonus_junior"], titre + " " + desc):
        score += niv["points_junior"]
        raisons.append("ouvert aux juniors")
    senior = trouves(niv["malus_senior"], titre)
    exp = offre.experience_min if offre.experience_min is not None else experience_demandee(desc)
    plafond = 100
    if senior:
        plafond = niv["plafond_senior"]
        raisons.append(f"poste {senior[0]}")
    elif exp is not None and exp > niv["experience_max_ans"]:
        if exp >= 5:
            plafond = niv["plafond_senior"]
        else:
            score += niv["points_experience"]
        raisons.append(f"{exp} ans d'expérience demandés")

    if offre.contrat:
        pts = None
        for nom, v in p["contrats"].items():
            if normaliser(nom) == normaliser(offre.contrat) or normaliser(offre.contrat).startswith(normaliser(nom)):
                pts = v
                break
        if pts:
            score += pts
            if pts > 0:
                raisons.append(offre.contrat)
            elif pts <= -40:
                raisons.append(f"{offre.contrat}, hors cible")

    dep = offre.departement or departement(offre.titre)
    if dep in DEPARTEMENTS_IDF or dep == "IDF":
        score += p["lieu"]["idf"]
        raisons.append("Île-de-France")
    elif dep:
        score += p["lieu"]["hors_idf"]
        raisons.append(f"hors IDF ({dep})")

    if offre.secteur_public:
        score += p.get("secteur_public", 0)
        raisons.append("fonction publique")

    offre.score = max(0, min(plafond, 100, score))
    offre.raisons = raisons
    return offre


def pertinente_sur_titre(offre: Offre, profil: Profil) -> bool:
    """Premier tri avant de télécharger la fiche complète : le titre doit parler de cyber,
    d'un thème favori ou d'IT, sans exclusion ni lieu clairement hors IDF."""
    scorer(offre, profil, titre_seulement=True)
    if offre.score == 0 and offre.raisons and offre.raisons[0].startswith("écartée"):
        return False
    if any(r.startswith("hors IDF") for r in offre.raisons):
        return False
    titre = normaliser(offre.titre)
    dom = profil.brut["domaine"]
    return any(trouves(dom[g]["termes"], titre) for g in ("coeur", "favoris", "annexes", "it"))
