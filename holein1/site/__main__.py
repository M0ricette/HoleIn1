"""Données du site privé : un seul fichier `recap.json` tiré du repo de données.

    python -m holein1.site --donnees donnees --sortie site/public/data

Le site lit ce récap figé au moment de la publication. Ce qui se modifie depuis le site, le suivi
des candidatures, les notes et la to-do, est lu et écrit en direct dans le repo de données.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

CHAMPS_OFFRE = ("cle", "source", "url", "titre", "entreprise", "lieu", "departement", "contrat", "salaire",
                "publiee_le", "secteur_public", "deja_postule", "score", "raisons", "nouvelle")
MAX_OFFRES = 300
JOURS_MAILS = 3  # mails des derniers jours, pour ne rien perdre si un matin est sauté


def _dernier(dossier: Path) -> dict | None:
    fichiers = sorted(dossier.glob("20*.json")) if dossier.exists() else []
    return json.loads(fichiers[-1].read_text(encoding="utf-8")) if fichiers else None


def construire(donnees: Path) -> dict:
    offres = _dernier(donnees / "offres") or {"jour": None, "offres": [], "bilan": {}}
    veille = _dernier(donnees / "veille")
    mails = []
    dossier_mails = donnees / "mails"
    for f in sorted(dossier_mails.glob("20*.json"))[-JOURS_MAILS:] if dossier_mails.exists() else []:
        mails += json.loads(f.read_text(encoding="utf-8"))["mails"]
    vus, uniques = set(), []
    for m in reversed(mails):  # le plus récent d'abord, un mail relu n'apparaît qu'une fois
        if m["cle"] not in vus:
            vus.add(m["cle"])
            uniques.append(m)
    topos = donnees / "veille" / "topos.json"
    return {
        "jour": offres["jour"],
        "offres": [{k: o.get(k) for k in CHAMPS_OFFRE} for o in offres["offres"][:MAX_OFFRES]],
        "sources_offres": {n: {"vues": b["vues"], "erreurs": len(b["erreurs"])} for n, b in offres["bilan"].items()},
        "mails": uniques,
        "veille": veille,
        "topos": json.loads(topos.read_text(encoding="utf-8"))[-30:] if topos.exists() else [],
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--donnees", default="donnees")
    ap.add_argument("--sortie", default="site/public/data")
    args = ap.parse_args(argv)
    sortie = Path(args.sortie)
    sortie.mkdir(parents=True, exist_ok=True)
    recap = construire(Path(args.donnees))
    (sortie / "recap.json").write_text(json.dumps(recap, ensure_ascii=False), encoding="utf-8")
    print(f"recap.json : {len(recap['offres'])} offres, {len(recap['mails'])} mails, "
          f"veille {'présente' if recap['veille'] else 'absente'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
