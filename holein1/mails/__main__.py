"""Tri des mails du matin.

    python -m holein1.mails --sortie donnees

Lit Gmail en lecture seule depuis le dernier passage, extrait les offres des alertes LinkedIn et
Indeed pour la recherche d'offres, fait classer le reste par Claude et relie les réponses de
recruteurs au suivi des candidatures, qu'il tient à jour quand la réponse ne laisse aucun doute.

Sorties, dans le repo de données privé :
    mails/AAAA-MM-JJ.json   mails triés du jour, sans les pubs
    mails/alertes.json      offres tirées des alertes, lues ensuite par `python -m holein1.offres`
    mails/etat.json         date du dernier passage et empreintes des mails déjà traités
    candidatures.csv        suivi des candidatures, mis à jour (refus, entretien, accusé de réception)
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from holein1 import candidatures
from holein1.mails import alertes
from holein1.mails.classement import classer
from holein1.mails.imap import BoiteGmail, requetes
from holein1.mails.message import Mail
from holein1.offres.texte import normaliser

log = logging.getLogger("holein1.mails")
MEMOIRE = 3000  # empreintes de mails déjà traités gardées


def lire_etat(chemin: Path) -> dict:
    if chemin.exists():
        return json.loads(chemin.read_text(encoding="utf-8"))
    return {"dernier_passage": None, "deja_vus": []}


def _date_fr(iso: str | None) -> str:
    try:
        return datetime.fromisoformat(iso).strftime("%d/%m/%Y") if iso else ""
    except ValueError:
        return ""


def relier_candidatures(m: Mail, suivi) -> bool:
    """Relie un mail de recruteur aux candidatures de la même entreprise, et tient le suivi à jour
    quand la candidature concernée ne fait aucun doute. Renvoie True si le suivi a changé."""
    entreprise, typ, poste = m.tri.get("entreprise"), m.tri.get("type"), m.tri.get("poste")
    if not suivi or m.tri.get("categorie") != "recruteur" or not entreprise:
        return False
    trouvees = suivi.pour_entreprise(entreprise)
    if poste and len(trouvees) > 1:
        trouvees.sort(key=lambda c: -candidatures.proximite_titres(c.poste, poste))
    m.tri["candidatures"] = [{"structure": c.structure, "poste": c.poste, "date": c.date, "statut": c.statut}
                             for c in trouvees[:3]]
    c = suivi.concernee(entreprise, poste)
    if c and typ == "refus" and "refus" not in normaliser(c.statut):
        c.statut = "Refusée"
        m.tri["suivi"] = f"« {c.poste} » passée en Refusée"
        return True
    if c and typ == "entretien" and normaliser(c.statut) not in ("entretien", "refusee"):
        c.statut = "Entretien"
        if m.tri.get("echeance"):
            c.autres["Date entretien"] = _date_fr(m.tri["echeance"])
        m.tri["suivi"] = f"« {c.poste} » passée en Entretien"
        return True
    # Sans intitulé, impossible de distinguer une nouvelle candidature d'une déjà notée
    deja = any(candidatures.proximite_titres(x.poste, poste) >= 0.3 for x in trouvees) if poste else bool(trouvees)
    if typ == "accuse_reception" and not c and not deja:
        nouvelle = candidatures.Candidature(structure=entreprise, poste=poste or "Poste non précisé", statut="Envoyée",
                                            date=_date_fr(m.date), autres={"Plateforme": "ajout auto depuis un mail"})
        suivi.ajouter(nouvelle)
        m.tri["suivi"] = "candidature ajoutée au suivi"
        return True
    if typ in ("entretien", "refus", "test") and not c:
        m.tri["a_verifier_dans_suivi"] = True  # la candidature concernée n'a pas pu être identifiée sans doute
    return False


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sortie", default="donnees")
    ap.add_argument("--jours", type=int, default=3, help="fenêtre du premier passage, en jours")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")

    utilisateur, mot_de_passe = os.environ.get("GMAIL_USER"), os.environ.get("GMAIL_APP_PASSWORD")
    if not utilisateur or not mot_de_passe:
        log.info("Gmail n'est pas configuré (GMAIL_USER, GMAIL_APP_PASSWORD) : tri des mails sauté.")
        return 0

    dossier = Path(args.sortie) / "mails"
    dossier.mkdir(parents=True, exist_ok=True)
    etat = lire_etat(dossier / "etat.json")
    aujourd_hui = datetime.now(ZoneInfo("Europe/Paris")).date()
    # Un jour de recouvrement avec le passage précédent : les empreintes évitent les doublons
    depuis = (date.fromisoformat(etat["dernier_passage"]) - timedelta(days=1)) if etat["dernier_passage"] \
        else aujourd_hui - timedelta(days=args.jours)
    deja_vus = set(etat["deja_vus"])

    with BoiteGmail(utilisateur, mot_de_passe) as boite:
        q = requetes(depuis)
        lus = {nom: [m for m in boite.lire(boite.chercher(req)) if m.cle not in deja_vus] for nom, req in q.items()}

    offres = [o for m in lus["alertes"] for o in alertes.extraire(m)]
    (dossier / "alertes.json").write_text(json.dumps(
        {"jour": aujourd_hui.isoformat(), "offres": [o.vers_dict() for o in offres]}, ensure_ascii=False, indent=1),
        encoding="utf-8")

    courrier = sorted(lus["courrier"], key=lambda m: m.date)
    classer(courrier)
    try:
        suivi = candidatures.charger(args.sortie)
    except Exception as e:
        log.warning("Fichier de candidatures illisible : %s", e.__class__.__name__)
        suivi = None
    if suivi and sum(relier_candidatures(m, suivi) for m in courrier):
        suivi.enregistrer(Path(args.sortie) / candidatures.FICHIER)

    gardes = [m for m in courrier if m.tri.get("categorie") != "ignorer"]
    gardes.sort(key=lambda m: (m.tri.get("priorite", 2), {"recruteur": 0, "action": 1}.get(m.tri.get("categorie"), 2)))
    sortie = dossier / f"{aujourd_hui.isoformat()}.json"
    precedent = json.loads(sortie.read_text(encoding="utf-8"))["mails"] if sortie.exists() else []
    sortie.write_text(json.dumps({
        "jour": aujourd_hui.isoformat(), "depuis": depuis.isoformat(),
        "mails": precedent + [m.vers_dict(avec_contenu=m.tri.get("categorie") in ("recruteur", "action")) for m in gardes],
    }, ensure_ascii=False, indent=1), encoding="utf-8")

    tous = lus["alertes"] + courrier
    etat = {"dernier_passage": aujourd_hui.isoformat(),
            "deja_vus": (etat["deja_vus"] + [m.cle for m in tous])[-MEMOIRE:]}
    (dossier / "etat.json").write_text(json.dumps(etat, indent=1), encoding="utf-8")

    # Seulement des chiffres dans les journaux : le repo de code est public
    compte = Counter(m.tri.get("categorie") for m in courrier)
    log.info("%d alertes lues → %d offres ; %d mails triés : %s", len(lus["alertes"]), len(offres), len(courrier),
             ", ".join(f"{k} {v}" for k, v in sorted(compte.items())))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(f"## Tri des mails\n\n{len(courrier)} mails triés, {compte.get('recruteur', 0)} de recruteurs, "
                    f"{compte.get('action', 0)} à traiter ; {len(offres)} offres tirées de {len(lus['alertes'])} alertes.\n\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
