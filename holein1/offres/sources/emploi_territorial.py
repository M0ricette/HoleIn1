"""Emploi Territorial : la recherche passe par des paramètres GET, ici filtrée sur la
région Île-de-France (code 11) et triée par date de publication."""
from __future__ import annotations

import re
from urllib.parse import urlencode

from bs4 import BeautifulSoup

from holein1.offres.modele import Offre
from holein1.offres.sources import Source
from holein1.offres.texte import departement, date_iso, html_vers_texte, jobposting_ld

SITE = "https://www.emploi-territorial.fr"


def parser_liste(html: str) -> list[Offre]:
    soup = BeautifulSoup(html, "lxml")
    offres = []
    for tr in soup.select("tr[id^='O']"):
        a = tr.select_one("a.lien-details-offre")
        if not a:
            continue
        coll = tr.select_one(".detail-offre-collectivite")
        employeur = coll.select_one(".valeur").get_text(" ", strip=True) if coll and coll.select_one(".valeur") else ""
        dep_nom = coll.select_one(".text-secondary").get_text(" ", strip=True) if coll and coll.select_one(".text-secondary") else ""
        # L'identifiant encode le département : O093… → 93
        dep = departement(dep_nom) or (tr["id"][2:4] if re.match(r"O0\d\d", tr["id"]) else None)
        badges = [b.get_text(strip=True) for b in tr.select(".badge")]
        date = tr.select_one("[data-tooltip^='publié le']")
        offres.append(Offre(
            source="emploi_territorial",
            source_id=tr["id"],
            url=SITE + a["href"].split("?")[0],
            titre=a.get_text(" ", strip=True),
            entreprise=employeur,
            lieu=dep_nom or None,
            departement=dep,
            contrat="Remplacement" if "Remplacement" in badges else ("Contractuel" if "Emploi temporaire" in badges else "Titulaire ou contractuel"),
            publiee_le=date_iso(date["data-tooltip"].replace("publié le", "").strip()) if date else None,
            secteur_public=True,
            description=" · ".join(dict.fromkeys(badges)),
        ))
    return offres


class EmploiTerritorial(Source):
    nom = "emploi_territorial"
    pages = 1

    def lister(self, session, requete, page):
        params = {"adv-search": requete, "adv-colonne": "DATE_DEBUT_PUB-D",
                  "search-region": "11", "colonne": "DATE_DEBUT_PUB"}
        r = session.get(f"{SITE}/emploi-mobilite/?{urlencode(params)}", timeout=20)
        r.raise_for_status()
        return parser_liste(r.text)

    def completer(self, session, offre):
        try:
            r = session.get(offre.url, timeout=20)
            if r.ok:
                soup = BeautifulSoup(r.text, "lxml")
                ld = jobposting_ld(soup) or {}
                desc = ld.get("description") or ""
                texte = html_vers_texte(desc) if desc else ""
                if len(texte) < 200:
                    corps = soup.select_one("main") or soup.body
                    texte = corps.get_text("\n", strip=True)[:8000] if corps else ""
                offre.description = "\n\n".join(filter(None, [offre.description, texte]))
        except Exception:
            pass
        return offre
