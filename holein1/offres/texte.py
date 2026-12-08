"""Outils texte et HTML partagés par les sources."""
from __future__ import annotations

import json
import re
import unicodedata

from bs4 import BeautifulSoup

DEPARTEMENTS_IDF = {"75", "77", "78", "91", "92", "93", "94", "95"}

# Noms de départements et villes d'IDF fréquents dans les offres, normalisés sans accents.
NOMS_IDF = {
    "paris": "75", "seine-et-marne": "77", "seine et marne": "77", "yvelines": "78",
    "essonne": "91", "hauts-de-seine": "92", "hauts de seine": "92",
    "seine-saint-denis": "93", "seine saint denis": "93", "val-de-marne": "94",
    "val de marne": "94", "val-d'oise": "95", "val d'oise": "95", "val d oise": "95",
    "ile-de-france": "IDF", "ile de france": "IDF", "la defense": "92",
    "nanterre": "92", "courbevoie": "92", "puteaux": "92", "boulogne-billancourt": "92",
    "issy-les-moulineaux": "92", "levallois-perret": "92", "montrouge": "92",
    "clichy": "92", "neuilly-sur-seine": "92", "rueil-malmaison": "92", "chatillon": "92",
    "saint-ouen": "93", "saint-denis": "93", "montreuil": "93", "pantin": "93",
    "aubervilliers": "93", "bobigny": "93", "noisy-le-grand": "93",
    "villejuif": "94", "creteil": "94", "ivry-sur-seine": "94", "vincennes": "94",
    "charenton-le-pont": "94", "fontenay-sous-bois": "94", "arcueil": "94", "rungis": "94",
    "versailles": "78", "elancourt": "78", "guyancourt": "78", "velizy-villacoublay": "78",
    "saint-quentin-en-yvelines": "78", "massy": "91", "evry": "91", "palaiseau": "91",
    "les ulis": "91", "saclay": "91", "cergy": "95", "argenteuil": "95", "roissy": "95",
    "marne-la-vallee": "77", "meaux": "77", "melun": "77", "serris": "77",
    # Grandes villes hors IDF, souvent écrites dans le titre (« Consultant cyber - Lyon »)
    "lyon": "69", "toulouse": "31", "marseille": "13", "aix-en-provence": "13", "aix en provence": "13",
    "bordeaux": "33", "nantes": "44", "lille": "59", "rennes": "35", "strasbourg": "67", "nice": "06",
    "sophia antipolis": "06", "sophia-antipolis": "06", "montpellier": "34", "grenoble": "38",
    "toulon": "83", "brest": "29", "rouen": "76", "tours": "37", "orleans": "45", "dijon": "21",
    "clermont-ferrand": "63", "metz": "57", "nancy": "54", "niort": "79", "le mans": "72", "angers": "49",
    "luxembourg": "LU", "bruxelles": "BE", "geneve": "CH", "lausanne": "CH",
}


def normaliser(s: str | None) -> str:
    """Minuscules, sans accents, espaces compactés."""
    if not s:
        return ""
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.replace("’", "'").replace("\xa0", " ")
    return re.sub(r"\s+", " ", s.lower()).strip()


def html_vers_texte(html: str | None) -> str:
    if not html:
        return ""
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    texte = soup.get_text("\n")
    texte = re.sub(r"[ \t\xa0]+", " ", texte)
    return re.sub(r"\n\s*\n+", "\n\n", texte).strip()


def departement(*textes: str | None) -> str | None:
    """Déduit un département à partir d'un lieu : « Paris - 75 », « Val de Marne (94) », « 94000 Créteil »…"""
    for t in textes:
        if not t:
            continue
        m = (re.search(r"\((\d{2,3}|2[AB])\)", t) or re.search(r"\s-\s(\d{2,3}|2[AB])\s*$", t)
             or re.match(r"\s*(\d{2}|2[AB])\s+-\s", t))
        if m:
            return m.group(1)
        m = re.search(r"\b((?:0[1-9]|[1-8]\d|9[0-5])\d{3})\b", t)
        if m:
            return m.group(1)[:2]
        n = normaliser(t)
        # Villes et départements d'abord, la région « Île-de-France » en dernier recours
        for nom, dep in sorted(NOMS_IDF.items(), key=lambda kv: kv[1] == "IDF"):
            if re.search(rf"(^|[^a-z]){re.escape(nom)}([^a-z]|$)", n):
                return dep
    return None


def jobposting_ld(soup: BeautifulSoup) -> dict | None:
    """Premier objet JSON-LD de type JobPosting, clés ramenées en minuscules."""
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw = (script.string or script.get_text() or "").strip()
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        candidats = data if isinstance(data, list) else [data, *(data.get("@graph") or [])]
        for c in candidats:
            if not isinstance(c, dict):
                continue
            t = c.get("@type")
            if t == "JobPosting" or (isinstance(t, list) and "JobPosting" in t):
                return {k.lower(): v for k, v in c.items()}
    return None


def nom_organisation(org) -> str:
    if isinstance(org, dict):
        return str(org.get("name") or "").strip()
    return str(org or "").strip()


def date_iso(s: str | None) -> str | None:
    """« 2026-12-07T22:07:02 » ou « 01/12/2026 » → « 2026-12-07 »."""
    if not s:
        return None
    s = str(s).strip()
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return m.group(0)
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})", s)
    if m:
        return f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
    return None
