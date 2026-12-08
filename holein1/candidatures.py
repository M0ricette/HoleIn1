"""Lecture du Google Sheet de suivi des candidatures, pour reconnaître une offre déjà postulée
et relier une réponse de recruteur à la bonne ligne.

L'accès passe par un compte de service Google en lecture seule : le Sheet est partagé avec son
adresse, et sa clé JSON est fournie dans GOOGLE_SA_JSON.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from urllib.parse import quote, urlsplit

from holein1.offres.texte import normaliser

API = "https://sheets.googleapis.com/v4/spreadsheets"
PORTEE = "https://www.googleapis.com/auth/spreadsheets.readonly"

# Colonnes reconnues, quel que soit l'onglet, d'après leur intitulé normalisé
COLONNES = {
    "statut": "statut", "date de candidature": "date", "structure": "structure",
    "nom du poste": "poste", "lien du poste": "lien",
}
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
    onglet: str = ""

    @property
    def spontanee(self) -> bool:
        return "spontan" in normaliser(self.poste)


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
    def __init__(self, candidatures: list[Candidature]):
        self.candidatures = candidatures

    def pour_offre(self, titre: str, entreprise: str, url: str = "", reference: str = "") -> Candidature | None:
        """Candidature correspondant à une offre : même lien, même référence notée dans le Sheet,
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


def depuis_lignes(lignes: list[list[str]], onglet: str = "") -> list[Candidature]:
    if not lignes:
        return []
    entetes = [COLONNES.get(normaliser(h)) for h in lignes[0]]
    if "structure" not in entetes:
        return []
    res = []
    for ligne in lignes[1:]:
        champs = {cle: (ligne[i].strip() if i < len(ligne) else "") for i, cle in enumerate(entetes) if cle}
        if champs.get("structure"):
            res.append(Candidature(onglet=onglet, **{k: champs.get(k, "") for k in ("structure", "poste", "date", "statut", "lien")}))
    return res


def charger(session=None) -> Suivi | None:
    """Lit tous les onglets du Sheet. Renvoie None si l'accès n'est pas configuré."""
    brut, sheet_id = os.environ.get("GOOGLE_SA_JSON"), os.environ.get("CANDIDATURES_SHEET_ID")
    if not brut or not sheet_id:
        return None
    from google.auth.transport.requests import AuthorizedSession
    from google.oauth2 import service_account

    infos = json.loads(brut)
    session = session or AuthorizedSession(service_account.Credentials.from_service_account_info(infos, scopes=[PORTEE]))
    r = session.get(f"{API}/{sheet_id}", params={"fields": "sheets.properties.title"}, timeout=20)
    r.raise_for_status()
    onglets = [s["properties"]["title"] for s in r.json().get("sheets", [])]
    candidatures = []
    for onglet in onglets:
        r = session.get(f"{API}/{sheet_id}/values/{quote(onglet)}", timeout=20)
        if r.ok:
            candidatures += depuis_lignes(r.json().get("values", []), onglet)
    return Suivi(candidatures)
