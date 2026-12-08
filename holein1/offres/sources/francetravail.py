"""France Travail : API officielle si FT_CLIENT_ID et FT_CLIENT_SECRET sont fournis,
sinon pages de recherche rendues côté serveur. Filtré sur la région Île-de-France."""
from __future__ import annotations

import os
import time
from urllib.parse import urlencode

from bs4 import BeautifulSoup

from holein1.offres.modele import Offre
from holein1.offres.sources import Source
from holein1.offres.texte import departement, date_iso

API = "https://api.francetravail.io/partenaire/offresdemploi/v2/offres/search"
JETON = "https://entreprise.francetravail.fr/connexion/oauth2/access_token?realm=/partenaire"
RECHERCHE = "https://candidat.francetravail.fr/offres/recherche"
DETAIL = "https://candidat.francetravail.fr/offres/recherche/detail/"
REGION_IDF = "11"


def parser_liste(html: str) -> list[Offre]:
    soup = BeautifulSoup(html, "lxml")
    offres = []
    for li in soup.select("li[data-id-offre]"):
        oid = li.get("data-id-offre")
        titre_el = li.select_one("h2, .t4")
        if not oid or not titre_el:
            continue
        entreprise, lieu = "", None
        sous = li.select_one("p.subtext, .subtext")
        if sous:
            parties = [p.strip() for p in " ".join(sous.get_text(" ").split()).split(" - ") if p.strip()]
            # Sans nom d'entreprise, la ligne commence directement par le département : « 78 - Vélizy »
            if parties and parties[0].isdigit():
                parties.insert(0, "")
            entreprise = parties[0] if parties else ""
            lieu = " - ".join(parties[1:]) or None
        c = li.select_one("p.contrat:not(.visible-xs), p.contrat, dd")
        contrat = None
        if c:
            premier = next((t.strip() for t in c.find_all(string=True, recursive=False) if t.strip()), "")
            contrat = (premier or c.get_text(" ", strip=True)).split(" - ")[0].split("\xa0")[0].strip() or None
        desc = li.select_one("p.description")
        apercu = desc.get_text(" ", strip=True) if desc else ""
        offres.append(Offre(source="francetravail", source_id=oid, url=DETAIL + oid,
                            titre=titre_el.get_text(" ", strip=True), entreprise=entreprise, lieu=lieu,
                            departement=departement(lieu), contrat=contrat, description=apercu))
    return offres


class FranceTravail(Source):
    nom = "francetravail"
    pages = 2

    def __init__(self):
        self._jeton: tuple[str, float] | None = None

    def _token(self, session) -> str | None:
        cid, secret = os.environ.get("FT_CLIENT_ID"), os.environ.get("FT_CLIENT_SECRET")
        if not cid or not secret:
            return None
        if self._jeton and self._jeton[1] > time.time():
            return self._jeton[0]
        r = session.post(JETON, data={"grant_type": "client_credentials", "client_id": cid,
                                      "client_secret": secret, "scope": "api_offresdemploiv2 o2dsoffre"}, timeout=20)
        if not r.ok:
            return None
        d = r.json()
        self._jeton = (d["access_token"], time.time() + d.get("expires_in", 1500) - 60)
        return self._jeton[0]

    @property
    def description_dans_liste(self):  # vrai seulement avec l'API
        return bool(os.environ.get("FT_CLIENT_ID"))

    def lister(self, session, requete, page):
        token = self._token(session)
        if token:
            params = {"motsCles": requete, "region": REGION_IDF, "range": f"{page * 50}-{page * 50 + 49}"}
            r = session.get(f"{API}?{urlencode(params)}", headers={"authorization": f"Bearer {token}",
                                                                   "accept": "application/json"}, timeout=20)
            if r.status_code == 204:
                return []
            r.raise_for_status()
            offres = []
            for j in r.json().get("resultats") or []:
                lieu = (j.get("lieuTravail") or {}).get("libelle")
                comp = ", ".join(c.get("libelle", "") for c in j.get("competences") or [])
                offres.append(Offre(
                    source="francetravail", source_id=str(j.get("id")),
                    url=(j.get("origineOffre") or {}).get("urlOrigine") or DETAIL + str(j.get("id")),
                    titre=(j.get("intitule") or "").strip(), entreprise=((j.get("entreprise") or {}).get("nom") or "").strip(),
                    lieu=lieu, departement=departement(lieu),
                    contrat=j.get("typeContratLibelle") or j.get("typeContrat"),
                    salaire=(j.get("salaire") or {}).get("libelle"), publiee_le=date_iso(j.get("dateCreation")),
                    description=(j.get("description") or "") + (f"\n\nCompétences : {comp}" if comp else ""),
                ))
            return offres
        params = {"motsCles": requete, "lieux": f"{REGION_IDF}R", "offresPartenaires": "true", "page": page + 1}
        r = session.get(f"{RECHERCHE}?{urlencode(params)}", timeout=20)
        r.raise_for_status()
        return parser_liste(r.text)

    def completer(self, session, offre):
        # Avec l'API, la description complète est déjà là. Sans elle, les fiches publiques
        # ne contiennent souvent pas l'offre (offres partenaires chargées en JavaScript) :
        # on garde l'aperçu de la liste plutôt que de lire une page qui parle d'autre chose.
        return offre
