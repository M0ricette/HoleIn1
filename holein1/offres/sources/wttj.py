"""Welcome to the Jungle, via l'index de recherche public Algolia utilisé par le site.

Le site lui-même bloque les robots (défi AWS WAF), mais l'index expose tous les champs
utiles en lecture seule : résumé, missions, profil, contrat, lieu, expérience minimale.
"""
from __future__ import annotations

import os
from urllib.parse import urlencode

from holein1.offres.modele import Offre
from holein1.offres.sources import Source
from holein1.offres.texte import html_vers_texte, departement, date_iso

APP_ID = os.environ.get("WTTJ_ALGOLIA_APP", "CSEKHVMS53")
CLE = os.environ.get("WTTJ_ALGOLIA_KEY", "4bd8f6215d0cc52b26430765769e65a0")
URL = f"https://{APP_ID.lower()}-dsn.algolia.net/1/indexes/*/queries"
INDEX = "wttj_jobs_production_fr"
SITE = "https://www.welcometothejungle.com"

CONTRATS = {
    "full_time": "CDI", "temporary": "CDD", "internship": "Stage", "apprenticeship": "Alternance",
    "vie": "VIE", "freelance": "Freelance", "part_time": "Temps partiel", "graduate_program": "Graduate program",
}


def _texte(v) -> str:
    if v is None:
        return ""
    if isinstance(v, str):
        return html_vers_texte(v) if "<" in v else v
    if isinstance(v, list):
        return "\n\n".join(filter(None, (_texte(x) for x in v)))
    if isinstance(v, dict):
        return "\n\n".join(filter(None, (_texte(x) for x in v.values())))
    return str(v)


def hit_vers_offre(h: dict) -> Offre | None:
    titre = (h.get("name") or "").strip()
    org = h.get("organization") or {}
    if not titre or not h.get("slug") or not org.get("slug"):
        return None
    bureaux = h.get("offices") or []
    bureau = bureaux[0] if bureaux else {}
    ville = bureau.get("city")
    region = bureau.get("state") or bureau.get("local_state") or ""
    dep = departement(ville, bureau.get("district"))
    if not dep and region:
        # Région connue : IDF, ou une autre région qui vaut « hors IDF »
        dep = "IDF" if "ile-de-france" in region.lower().replace("î", "i") else region
    description = "\n\n".join(filter(None, [
        _texte(h.get("summary")), _texte(h.get("key_missions")), _texte(h.get("profile")),
    ]))
    salaire = None
    if h.get("salary_minimum") or h.get("salary_maximum"):
        mini, maxi = h.get("salary_minimum"), h.get("salary_maximum")
        salaire = f"{mini}–{maxi} {h.get('salary_currency') or 'EUR'}" if mini and maxi and mini != maxi else f"{mini or maxi} {h.get('salary_currency') or 'EUR'}"
    exp = h.get("experience_level_minimum")
    return Offre(
        source="wttj",
        source_id=str(h.get("objectID")),
        url=f"{SITE}/fr/companies/{org['slug']}/jobs/{h['slug']}",
        titre=titre,
        entreprise=(org.get("name") or "").strip(),
        lieu=", ".join(filter(None, [ville, region])) or None,
        departement=dep,
        contrat=CONTRATS.get((h.get("contract_type") or "").lower(), h.get("contract_type")),
        salaire=salaire,
        publiee_le=date_iso(h.get("published_at")),
        description=description,
        experience_min=int(exp) if isinstance(exp, (int, float)) else None,
    )


class WTTJ(Source):
    nom = "wttj"
    pages = 2
    description_dans_liste = True

    def lister(self, session, requete, page):
        params = urlencode({"query": requete, "hitsPerPage": 50, "page": page,
                            "filters": "offices.country_code:FR"})
        r = session.post(
            URL,
            json={"requests": [{"indexName": INDEX, "params": params}]},
            headers={"x-algolia-api-key": CLE, "x-algolia-application-id": APP_ID,
                     "referer": f"{SITE}/", "origin": SITE, "content-type": "application/json"},
            timeout=20,
        )
        r.raise_for_status()
        hits = (r.json().get("results") or [{}])[0].get("hits") or []
        return [o for o in (hit_vers_offre(h) for h in hits) if o]
