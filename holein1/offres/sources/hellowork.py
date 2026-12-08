"""HelloWork : résultats rendus côté serveur, fiches détail avec JSON-LD JobPosting."""
from __future__ import annotations

import re
from urllib.parse import urlencode

from bs4 import BeautifulSoup

from holein1.offres.modele import Offre
from holein1.offres.sources import Source
from holein1.offres.texte import departement, date_iso, html_vers_texte, jobposting_ld

SITE = "https://www.hellowork.com"
CONTRATS = {"CDI", "CDD", "Alternance", "Stage", "Freelance", "Intérim", "Interim", "VIE"}


def parser_liste(html: str) -> list[Offre]:
    soup = BeautifulSoup(html, "lxml")
    offres, vus = [], set()
    for inp in soup.select("input[name='offerId']"):
        oid = inp.get("value") or ""
        if not oid or oid in vus:
            continue
        carte = inp.parent
        for _ in range(10):
            if carte is None or carte.find("h3"):
                break
            carte = carte.parent
        if carte is None or not carte.find("h3"):
            continue
        h3 = carte.find("h3")
        lignes = [l.strip() for l in h3.get_text("\n").split("\n") if l.strip()]
        if not lignes:
            continue
        lien = h3.find_parent("a") or h3.find("a")
        href = lien.get("href") if lien else ""
        url = SITE + href if href.startswith("/") else (href or f"{SITE}/fr-fr/emplois/{oid}.html")
        lieu = contrat = salaire = None
        for ligne in (l.strip() for l in carte.get_text("\n").split("\n")):
            if not ligne:
                continue
            if not lieu and re.match(r"^.+ - \d{2,3}$", ligne):
                lieu = ligne
            elif not contrat and ligne in CONTRATS:
                contrat = ligne
            elif not salaire and "€" in ligne:
                salaire = ligne
        vus.add(oid)
        offres.append(Offre(source="hellowork", source_id=oid, url=url.split("?")[0], titre=lignes[0],
                            entreprise=lignes[1] if len(lignes) > 1 else "", lieu=lieu,
                            departement=departement(lieu), contrat=contrat, salaire=salaire))
    return offres


class HelloWork(Source):
    nom = "hellowork"
    pages = 2

    def lister(self, session, requete, page):
        params = {"k": requete, "l": "Île-de-France"}
        if page > 0:
            params["p"] = page + 1
        r = session.get(f"{SITE}/fr-fr/emploi/recherche.html?{urlencode(params)}", timeout=20)
        r.raise_for_status()
        return parser_liste(r.text)

    def completer(self, session, offre):
        try:
            r = session.get(offre.url, timeout=20)
            if r.ok:
                soup = BeautifulSoup(r.text, "lxml")
                ld = jobposting_ld(soup) or {}
                if ld.get("description"):
                    offre.description = html_vers_texte(ld["description"])
                    offre.publiee_le = offre.publiee_le or date_iso(ld.get("dateposted"))
                else:
                    bloc = soup.select_one("[itemprop='description'], [data-testid='offer-description'], .offer-description, #offer-panel, article")
                    offre.description = bloc.get_text("\n", strip=True) if bloc else ""
        except Exception:
            pass
        return offre
