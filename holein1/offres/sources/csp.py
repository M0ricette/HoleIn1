"""Choisir le service public : pages de résultats rendues côté serveur (cartes DSFR),
fiches détail avec un JSON-LD JobPosting."""
from __future__ import annotations

import re
from urllib.parse import quote

from bs4 import BeautifulSoup

from holein1.offres.modele import Offre
from holein1.offres.sources import Source
from holein1.offres.texte import departement, date_iso, jobposting_ld, html_vers_texte, normaliser

SITE = "https://choisirleservicepublic.gouv.fr"
MOIS = {"janvier": "01", "fevrier": "02", "mars": "03", "avril": "04", "mai": "05", "juin": "06",
        "juillet": "07", "aout": "08", "septembre": "09", "octobre": "10", "novembre": "11", "decembre": "12"}


def _slug(requete: str) -> str:
    return quote(re.sub(r"[^a-z0-9]+", "-", normaliser(requete)).strip("-"))


def _date_fr(texte: str) -> str | None:
    m = re.search(r"(\d{1,2}) (\w+) (\d{4})", normaliser(texte))
    if m and m.group(2) in MOIS:
        return f"{m.group(3)}-{MOIS[m.group(2)]}-{int(m.group(1)):02d}"
    return None


def parser_liste(html: str) -> list[Offre]:
    soup = BeautifulSoup(html, "lxml")
    offres = []
    for a in soup.select("h3.fr-card__title a[href*='/offre-emploi/']"):
        url = a["href"].split("?")[0]
        m = re.search(r"reference-([\w-]+?)/?$", url)
        carte = a.find_parent(class_="fr-card__content") or a.parent
        champs = {}
        for li in carte.select("ul.fr-card__desc li"):
            sr = li.select_one(".sr-only")
            cle = normaliser(sr.get_text()).rstrip(" :") if sr else "date"
            if sr:
                sr.extract()
            champs[cle] = li.get_text(" ", strip=True)
        lieu = champs.get("localisation")
        offres.append(Offre(
            source="csp",
            source_id=m.group(1) if m else url,
            url=url,
            titre=a.get_text(" ", strip=True),
            entreprise=champs.get("employeur", ""),
            lieu=lieu,
            departement=departement(lieu),
            contrat=None,
            publiee_le=_date_fr(champs.get("date", "")),
            secteur_public=True,
        ))
    return offres


def completer_depuis_html(offre: Offre, html: str) -> Offre:
    soup = BeautifulSoup(html, "lxml")
    ld = jobposting_ld(soup) or {}
    desc = ld.get("description") or ""
    corps = soup.select_one("main") or soup.body
    texte_page = corps.get_text(" ", strip=True) if corps else ""
    # La fiche porte la nature du poste (titulaires / contractuels) et l'expérience souhaitée
    extrait = ""
    m = re.search(r"Nature de l.emploi(.{0,400}?)Vos missions", texte_page)
    if m:
        extrait = m.group(1)
    offre.description = "\n\n".join(filter(None, [extrait.strip(), html_vers_texte(desc) if "<" in desc else desc.strip()]))
    if not offre.description:
        offre.description = texte_page[:6000]
    if not offre.publiee_le:
        offre.publiee_le = date_iso(ld.get("dateposted"))
    n = normaliser(texte_page)
    if "contractuels" in n and not offre.contrat:
        offre.contrat = "Contractuel"
    return offre


class ChoisirLeServicePublic(Source):
    nom = "csp"
    pages = 2

    def lister(self, session, requete, page):
        url = f"{SITE}/nos-offres/filtres/mot-cles/{_slug(requete)}/"
        if page > 0:
            url += f"page/{page + 1}/"
        r = session.get(url, timeout=20)
        if r.status_code == 404:
            return []
        r.raise_for_status()
        return parser_liste(r.text)

    def completer(self, session, offre):
        try:
            r = session.get(offre.url, timeout=20)
            if r.ok:
                completer_depuis_html(offre, r.text)
        except Exception:
            pass
        return offre
