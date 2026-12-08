"""Lecture des flux RSS de veille et du catalogue CISA des failles exploitées."""
from __future__ import annotations

import html
import re
from dataclasses import dataclass, asdict
from datetime import date, datetime, timezone

import feedparser
import requests

from holein1.offres.http import DELAI

# nom, adresse, langue, catégorie. Le poids sert à départager les sujets quand Claude n'est pas disponible.
FLUX = [
    ("CERT-FR alertes", "https://cert.cyber.gouv.fr/alerte/feed/", "fr", "alerte"),
    ("CERT-FR actualité", "https://cert.cyber.gouv.fr/actualite/feed/", "fr", "actu"),
    ("CERT-FR menaces", "https://cert.cyber.gouv.fr/cti/feed/", "fr", "actu"),
    ("Le Monde Informatique", "https://www.lemondeinformatique.fr/flux-rss/thematique/securite/rss.xml", "fr", "actu"),
    ("ZATAZ", "https://www.zataz.com/feed/", "fr", "actu"),
    ("Numerama Cyberguerre", "https://www.numerama.com/cyberguerre/feed/", "fr", "actu"),
    ("CNIL", "https://www.cnil.fr/fr/rss.xml", "fr", "actu"),
    ("BleepingComputer", "https://www.bleepingcomputer.com/feed/", "en", "actu"),
    ("The Hacker News", "https://feeds.feedburner.com/TheHackersNews", "en", "actu"),
    ("The Record", "https://therecord.media/feed", "en", "actu"),
    ("SecurityWeek", "https://www.securityweek.com/feed/", "en", "actu"),
    ("Krebs on Security", "https://krebsonsecurity.com/feed/", "en", "actu"),
    ("Dark Reading", "https://www.darkreading.com/rss.xml", "en", "actu"),
]
KEV = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
RESUME_MAX = 400


@dataclass
class Article:
    source: str
    titre: str
    lien: str
    date: str | None  # ISO, UTC
    resume: str = ""
    langue: str = "fr"
    categorie: str = "actu"

    def vers_dict(self) -> dict:
        return asdict(self)


def _propre(texte: str) -> str:
    texte = re.sub(r"<[^>]+>", " ", texte or "")
    return re.sub(r"\s+", " ", html.unescape(texte)).strip()


def _date(entree) -> str | None:
    t = entree.get("published_parsed") or entree.get("updated_parsed")
    return datetime(*t[:6], tzinfo=timezone.utc).isoformat() if t else None


def analyser(contenu: bytes, source: str, langue: str = "fr", categorie: str = "actu") -> list[Article]:
    d = feedparser.parse(contenu)
    res = []
    for e in d.entries:
        lien, titre = (e.get("link") or "").strip(), _propre(e.get("title", ""))
        if not titre or not lien.startswith(("https://", "http://")):
            continue
        resume = _propre(e.get("summary") or "")
        if len(resume) > RESUME_MAX:
            resume = resume[:RESUME_MAX].rsplit(" ", 1)[0] + "…"
        res.append(Article(source, titre[:250], lien, _date(e), resume, langue, categorie))
    return res


def lire(session: requests.Session, depuis: datetime) -> tuple[list[Article], dict]:
    """Articles publiés depuis `depuis`, toutes sources confondues, et bilan par source."""
    articles, bilan = [], {}
    for nom, url, langue, cat in FLUX:
        try:
            r = session.get(url, timeout=DELAI)
            r.raise_for_status()
            lus = analyser(r.content, nom, langue, cat)
            recents = [a for a in lus if a.date and datetime.fromisoformat(a.date) >= depuis]
            articles += recents
            bilan[nom] = {"lus": len(lus), "recents": len(recents), "erreur": None if lus else "flux vide ou illisible"}
        except Exception as e:  # une source en panne ne bloque pas les autres
            code = getattr(getattr(e, "response", None), "status_code", None)
            bilan[nom] = {"lus": 0, "recents": 0, "erreur": f"HTTP {code}" if code else e.__class__.__name__}
    return articles, bilan


def failles_exploitees(session: requests.Session, depuis: date) -> list[dict]:
    """Failles ajoutées au catalogue CISA KEV depuis `depuis` : exploitées pour de vrai, à corriger en priorité."""
    r = session.get(KEV, timeout=DELAI)
    r.raise_for_status()
    res = []
    for v in r.json().get("vulnerabilities", []):
        try:
            ajout = date.fromisoformat(v.get("dateAdded", ""))
        except ValueError:
            continue
        if ajout >= depuis:
            res.append({"cve": v.get("cveID"), "editeur": v.get("vendorProject"), "produit": v.get("product"),
                        "nom": v.get("vulnerabilityName"), "ajout": ajout.isoformat(),
                        "rancongiciel": v.get("knownRansomwareCampaignUse") == "Known"})
    return sorted(res, key=lambda v: v["ajout"], reverse=True)
