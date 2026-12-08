"""Talent.com (France) : application Next.js rendue côté serveur, cartes repérées par data-testid."""
from __future__ import annotations

from urllib.parse import urlencode

from bs4 import BeautifulSoup

from holein1.offres.modele import Offre
from holein1.offres.sources import Source
from holein1.offres.texte import departement, date_iso, html_vers_texte, jobposting_ld

SITE = "https://fr.talent.com"


def _classe(el, morceau: str):
    """Les classes CSS sont hachées à chaque build (« JobCard_company__NmRol ») : on cherche par préfixe."""
    return el.find(class_=lambda c: c and morceau in c)


def parser_liste(html: str) -> list[Offre]:
    # Depuis fin 2026, seule la première carte est rendue côté serveur, le reste arrive en
    # JavaScript : Talent.com apporte donc peu d'offres par requête, surtout en doublon.
    soup = BeautifulSoup(html, "lxml")
    offres = []
    for cont in soup.select("[data-job-id]"):
        carte = cont.find("article") or cont
        h2 = carte.find("h2")
        jid = cont.get("data-new-id") or cont.get("data-job-id")
        if not jid or not h2:
            continue
        ent = _classe(carte, "JobCard_company")
        lieu_el = _classe(carte, "JobCard_location")
        apercu = _classe(carte, "JobCard_snippet")
        temps = carte.find("time")
        lieu = lieu_el.get_text(" ", strip=True) if lieu_el else ""
        dep = departement(lieu)
        if not dep and "ile-de-france" in lieu.lower().replace("î", "i"):
            dep = "IDF"
        offres.append(Offre(source="talent", source_id=jid, url=f"{SITE}/view?id={jid}",
                            titre=h2.get_text(" ", strip=True),
                            entreprise=ent.get_text(" ", strip=True) if ent else "",
                            lieu=lieu or None, departement=dep,
                            publiee_le=date_iso(temps.get("datetime")) if temps else None,
                            description=apercu.get_text(" ", strip=True).replace("Voir plus", "").strip() if apercu else ""))
    return offres


class Talent(Source):
    nom = "talent"
    pages = 1

    def lister(self, session, requete, page):
        params = {"k": requete, "l": "Île-de-France"}
        if page > 0:
            params["p"] = page + 1
        r = session.get(f"{SITE}/jobs?{urlencode(params)}", timeout=20)
        r.raise_for_status()
        return parser_liste(r.text)

    def completer(self, session, offre):
        try:
            r = session.get(offre.url, timeout=20)
            if r.ok:
                soup = BeautifulSoup(r.text, "lxml")
                ld = jobposting_ld(soup) or {}
                if ld.get("description"):
                    texte = html_vers_texte(ld["description"])
                    if len(texte) > len(offre.description):
                        offre.description = texte
                    offre.publiee_le = offre.publiee_le or date_iso(ld.get("dateposted"))
                    if ld.get("employmenttype") and not offre.contrat:
                        et = ld["employmenttype"]
                        offre.contrat = et[0] if isinstance(et, list) else str(et)
        except Exception:
            pass
        return offre
