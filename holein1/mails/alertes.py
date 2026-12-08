"""Offres contenues dans les mails d'alerte LinkedIn et Indeed.

LinkedIn bloque les serveurs de GitHub et Indeed n'a pas d'accès simple : leurs alertes mail sont
donc la seule façon de les suivre. Les liens de suivi sont remplacés par l'adresse publique de l'offre.
"""
from __future__ import annotations

import re

from bs4 import BeautifulSoup

from holein1.mails.message import Mail
from holein1.offres.modele import Offre
from holein1.offres.texte import date_iso, departement


def _lignes(el, minimum: int = 3, hauteur: int = 6) -> list[str]:
    """Textes du plus petit bloc parent qui contient au moins `minimum` lignes."""
    c = el
    for _ in range(hauteur):
        if c.parent is None:
            break
        c = c.parent
        lignes = [x.strip() for x in c.get_text("\n").split("\n") if x.strip()]
        if len(lignes) >= minimum:
            return [l.replace("\xa0", " ") for l in lignes]
    return []


def depuis_linkedin(mail: Mail) -> list[Offre]:
    soup = BeautifulSoup(mail.html or "", "lxml")
    offres, vus = [], set()
    for a in soup.find_all("a", href=re.compile(r"/jobs/view/\d+")):
        titre = a.get_text(" ", strip=True)
        jid = re.search(r"/jobs/view/(\d+)", a["href"]).group(1)
        if not titre or jid in vus:
            continue
        vus.add(jid)
        lignes = _lignes(a)
        entreprise, lieu = "", None
        if len(lignes) > 1 and " · " in lignes[1]:
            entreprise, _, lieu = lignes[1].partition(" · ")
        lieu_net = re.sub(r"\s*\((Hybride|Sur site|À distance|Remote|On-site|Hybrid)\)", "", lieu or "").strip()
        offres.append(Offre(source="linkedin", source_id=jid, url=f"https://www.linkedin.com/jobs/view/{jid}/",
                            titre=titre, entreprise=entreprise.strip(), lieu=lieu or None,
                            departement=departement(lieu_net), publiee_le=date_iso(mail.date),
                            description=" · ".join(lignes[2:6])))
    return offres


def depuis_indeed(mail: Mail) -> list[Offre]:
    soup = BeautifulSoup(mail.html or "", "lxml")
    offres, vus = [], set()
    for a in soup.find_all("a", href=re.compile(r"indeed\.[a-z.]+/(rc/clk|pagead/clk|viewjob)")):
        titre = a.get_text(" ", strip=True)
        if len(titre) < 6 or titre in vus:
            continue
        m = re.search(r"[?&]jk=([0-9a-f]+)", a["href"])
        lignes = _lignes(a)
        # Sans identifiant d'offre, il ne reste qu'un lien publicitaire de suivi : on l'ignore
        if not m or len(lignes) < 3 or lignes[0] != titre:
            continue
        vus.add(titre)
        jk = m.group(1)
        offres.append(Offre(source="indeed", source_id=jk, url=f"https://fr.indeed.com/viewjob?jk={jk}",
                            titre=titre, entreprise=lignes[1],
                            lieu=lignes[2], departement=departement(lignes[2]), publiee_le=date_iso(mail.date),
                            description=" · ".join(lignes[3:6])))
    return offres


def extraire(mail: Mail) -> list[Offre]:
    if mail.domaine.endswith("linkedin.com"):
        return depuis_linkedin(mail)
    if "indeed" in mail.domaine:
        return depuis_indeed(mail)
    return []
