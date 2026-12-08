"""Suivi des candidatures, dans un fichier propre à l'application : `candidatures.csv` du repo
de données privé.

Le fichier garde les colonnes de l'ancien Google Sheet, pour pouvoir l'amorcer avec un simple
export CSV de celui-ci. Il s'ouvre directement dans Excel : séparateur point-virgule, UTF-8 avec BOM.
Il sert à reconnaître une offre déjà postulée, et le tri des mails le tient à jour quand une
réponse de recruteur ne laisse aucun doute sur la candidature concernée.
"""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from holein1.offres.texte import normaliser

FICHIER = "candidatures.csv"
ENTETES = ["Statut", "Date de candidature", "Structure", "Nom du poste", "Lien du poste", "CV",
           "Lettre de motivation", "Plateforme", "Recruteur", "Date de relance", "Date entretien"]
# Colonnes lues, d'après leur intitulé normalisé ; les autres sont conservées telles quelles
COLONNES = {
    "statut": "statut", "date de candidature": "date", "structure": "structure",
    "nom du poste": "poste", "lien du poste": "lien",
}
STATUTS_FINAUX = {"refusee", "expiree", "offre cloturee", "acceptee", "abandonnee"}
MOTS_VIDES = {"de", "des", "du", "la", "le", "les", "en", "et", "a", "au", "aux", "d", "l", "h", "f", "x",
              "hf", "fh", "the", "of", "and", "pour", "un", "une", "chez", "cdi", "stage", "junior"}
MOTS_SOCIETE = {"groupe", "group", "sa", "sas", "sasu", "france", "fr", "consulting", "services", "the"}


@dataclass
class Candidature:
    structure: str
    poste: str
    date: str = ""
    statut: str = ""
    lien: str = ""
    autres: dict = field(default_factory=dict)  # colonnes non utilisées par l'application, gardées intactes

    @property
    def spontanee(self) -> bool:
        return "spontan" in normaliser(self.poste)

    @property
    def terminee(self) -> bool:
        return normaliser(self.statut) in STATUTS_FINAUX


def _jetons(texte: str, vides: set[str]) -> set[str]:
    return {m for m in re.findall(r"[a-z0-9]+", normaliser(texte)) if m not in vides and len(m) > 1}


def meme_entreprise(a: str, b: str) -> bool:
    ja, jb = _jetons(a, MOTS_SOCIETE), _jetons(b, MOTS_SOCIETE)
    if not ja or not jb:
        return False
    na, nb = " ".join(sorted(ja)), " ".join(sorted(jb))
    return ja <= jb or jb <= ja or (len(na) >= 4 and (na in nb or nb in na))


def proximite_titres(a: str, b: str) -> float:
    ja, jb = _jetons(a, MOTS_VIDES), _jetons(b, MOTS_VIDES)
    if not ja or not jb:
        return 0.0
    return len(ja & jb) / len(ja | jb)


def _url(u: str) -> str:
    p = urlsplit(u.strip())
    return f"{p.netloc.removeprefix('www.')}{p.path.rstrip('/')}".lower() if p.netloc else ""


class Suivi:
    def __init__(self, candidatures: list[Candidature], entetes: list[str] | None = None):
        self.candidatures = candidatures
        self.entetes = entetes or list(ENTETES)

    def pour_offre(self, titre: str, entreprise: str, url: str = "", reference: str = "") -> Candidature | None:
        """Candidature correspondant à une offre : même lien, même référence notée dans le suivi,
        ou même entreprise et intitulé proche."""
        u = _url(url)
        ref = reference.strip() if len(reference.strip()) >= 6 else ""
        for c in self.candidatures:
            if u and c.lien and _url(c.lien) == u:
                return c
            if ref and (ref in c.poste or ref in c.lien):
                return c
        meilleure, score = None, 0.0
        for c in self.candidatures:
            if c.spontanee or not meme_entreprise(c.structure, entreprise):
                continue
            s = proximite_titres(c.poste, titre)
            if s >= 0.5 and s > score:
                meilleure, score = c, s
        return meilleure

    def pour_entreprise(self, entreprise: str) -> list[Candidature]:
        return [c for c in self.candidatures if entreprise and meme_entreprise(c.structure, entreprise)]

    def concernee(self, entreprise: str, poste: str | None = None) -> Candidature | None:
        """La candidature visée par une réponse, seulement si aucun doute n'est possible : une seule
        candidature en cours dans l'entreprise, ou un intitulé nettement plus proche que les autres."""
        en_cours = [c for c in self.pour_entreprise(entreprise) if not c.terminee]
        if len(en_cours) == 1 and (not poste or _proche(en_cours[0], poste, 0.2)):
            return en_cours[0]
        if poste and len(en_cours) > 1:
            notes = sorted(((proximite_titres(c.poste, poste), i) for i, c in enumerate(en_cours)), reverse=True)
            if notes[0][0] >= 0.5 and notes[0][0] - notes[1][0] >= 0.25:
                return en_cours[notes[0][1]]
        return None

    def ajouter(self, c: Candidature) -> None:
        self.candidatures.append(c)

    def vers_csv(self) -> str:
        """Texte CSV prêt pour Excel : BOM UTF-8, point-virgule."""
        sortie = io.StringIO()
        w = csv.writer(sortie, delimiter=";", lineterminator="\r\n")
        w.writerow(self.entetes)
        inverse = {normaliser(h): h for h in self.entetes}
        for c in self.candidatures:
            ligne = dict(c.autres)
            for cle_norm, attr in COLONNES.items():
                if cle_norm in inverse:
                    ligne[inverse[cle_norm]] = getattr(c, attr)
            w.writerow([ligne.get(h, "") for h in self.entetes])
        return "﻿" + sortie.getvalue()

    def enregistrer(self, chemin: Path) -> None:
        chemin.write_text(self.vers_csv(), encoding="utf-8", newline="")


def _proche(c: Candidature, poste: str, seuil: float) -> bool:
    return c.spontanee or proximite_titres(c.poste, poste) >= seuil or not _jetons(c.poste, MOTS_VIDES)


def depuis_texte(texte: str) -> Suivi:
    """Lit un CSV exporté d'Excel ou de Google Sheets, séparé par des virgules ou des points-virgules."""
    texte = texte.lstrip("﻿")
    if not texte.strip():
        return Suivi([])
    premiere = texte.splitlines()[0]
    separateur = ";" if premiere.count(";") >= premiere.count(",") else ","
    lignes = list(csv.reader(io.StringIO(texte), delimiter=separateur))
    entetes = [h.strip() for h in lignes[0]]
    # L'ancien Sheet appelait la colonne de plateforme « Contacter via Linkedin »
    entetes = ["Plateforme" if normaliser(h) == "contacter via linkedin" else h for h in entetes]
    cles = [COLONNES.get(normaliser(h)) for h in entetes]
    if "structure" not in cles:
        raise ValueError("Le fichier de candidatures doit avoir une colonne « Structure »")
    res = []
    for ligne in lignes[1:]:
        champs, autres = {}, {}
        for i, h in enumerate(entetes):
            v = ligne[i].strip() if i < len(ligne) else ""
            if cles[i]:
                champs[cles[i]] = v
            elif h:
                autres[h] = v
        if not champs.get("structure"):
            continue
        res.append(Candidature(autres=autres, **{k: champs.get(k, "") for k in ("structure", "poste", "date", "statut", "lien")}))
    return Suivi(res, entetes)


def charger(dossier: str | Path = "donnees") -> Suivi | None:
    """Lit `candidatures.csv` du dossier de données. Renvoie None s'il n'existe pas encore."""
    chemin = Path(dossier) / FICHIER
    if not chemin.exists():
        return None
    return depuis_texte(chemin.read_text(encoding="utf-8-sig"))
