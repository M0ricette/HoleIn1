"""APEC, via le webservice de recherche utilisé par le site, filtré sur l'Île-de-France.

Les fiches détail sont une application Angular vide pour un navigateur classique, mais
l'APEC sert une version rendue côté serveur aux robots des réseaux sociaux.
"""
from __future__ import annotations

from bs4 import BeautifulSoup

from holein1.offres.modele import Offre
from holein1.offres.sources import Source
from holein1.offres.texte import departement, date_iso, html_vers_texte

URL = "https://www.apec.fr/cms/webservices/rechercheOffre"
LIEU_IDF = "711"
CONTRATS = {"101888": "CDI", "101887": "CDD", "101889": "Intérim", "597137": "Alternance",
            "597138": "Stage", "597139": "Freelance"}
EN_TETES_API = {
    "accept": "application/json, text/plain, */*",
    "content-type": "application/json",
    "referer": "https://www.apec.fr/candidat/recherche-emploi.html/emploi",
    "origin": "https://www.apec.fr",
}
EN_TETES_DETAIL = {"user-agent": "facebookexternalhit/1.1", "accept": "text/html"}


def resultat_vers_offre(j: dict) -> Offre | None:
    num = str(j.get("numeroOffre") or j.get("id") or "")
    titre = (j.get("intitule") or "").strip()
    if not num or not titre:
        return None
    entreprise = j.get("nomCommercial") or ""
    client = j.get("clientReel")
    if not entreprise and isinstance(client, str) and client not in ("True", "False", "None"):
        entreprise = client
    lieu = j.get("lieuTexte") or ""
    return Offre(
        source="apec",
        source_id=num,
        url=f"https://www.apec.fr/candidat/recherche-emploi.html/emploi/detail-offre/{num}",
        titre=titre,
        entreprise=str(entreprise).strip(),
        lieu=lieu or None,
        departement=departement(lieu),
        contrat=CONTRATS.get(str(j.get("typeContrat")), "CDI"),
        salaire=(j.get("salaireTexte") or "").strip() or None,
        publiee_le=date_iso(j.get("datePublication")),
        description=(j.get("texteOffre") or "").strip(),
    )


class Apec(Source):
    nom = "apec"
    pages = 2

    def __init__(self):
        self._prechauffee = False

    def lister(self, session, requete, page):
        if not self._prechauffee:
            # Comme un navigateur : la page de recherche d'abord, pour les cookies de session
            session.get(EN_TETES_API["referer"], timeout=20)
            self._prechauffee = True
        corps = {
            "motsCles": requete, "lieux": [LIEU_IDF], "fonctions": [], "secteursActivite": [],
            "typesContrat": [], "typesConvention": ["143684", "143685", "143686", "143687", "143706"],
            "niveauxExperience": [], "sorts": [{"type": "DATE", "direction": "DESCENDING"}],
            "pagination": {"startIndex": page * 20, "range": 20}, "activeFiltre": True, "typeClient": "CADRE",
        }
        r = session.post(URL, json=corps, headers=EN_TETES_API, timeout=20)
        r.raise_for_status()
        return [o for o in (resultat_vers_offre(j) for j in r.json().get("resultats") or []) if o]

    def completer(self, session, offre):
        try:
            r = session.get(offre.url, headers=EN_TETES_DETAIL, timeout=20)
            if r.ok:
                soup = BeautifulSoup(r.text, "lxml")
                paragraphes = "\n\n".join(p.get_text(" ", strip=True) for p in soup.select("body p"))
                texte = paragraphes if len(paragraphes) > 300 else html_vers_texte(r.text)
                if len(texte) > len(offre.description):
                    offre.description = texte
        except Exception:
            pass
        return offre
