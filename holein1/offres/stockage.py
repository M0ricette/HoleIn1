"""Mémoire des offres déjà vues (SQLite), pour ne remonter chaque matin que les nouvelles."""
from __future__ import annotations

import json
import sqlite3
from datetime import date
from pathlib import Path

from holein1.offres.modele import Offre

SCHEMA = """
CREATE TABLE IF NOT EXISTS offres (
    cle TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    source_id TEXT NOT NULL,
    url TEXT NOT NULL,
    titre TEXT NOT NULL,
    entreprise TEXT,
    lieu TEXT,
    contrat TEXT,
    score INTEGER NOT NULL,
    raisons TEXT,
    publiee_le TEXT,
    vue_le TEXT NOT NULL,
    derniere_vue TEXT NOT NULL,
    autres_sources TEXT DEFAULT '[]'
);
CREATE INDEX IF NOT EXISTS idx_vue_le ON offres(vue_le);
"""


class Stockage:
    def __init__(self, chemin: Path):
        chemin.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(chemin)
        self.db.executescript(SCHEMA)

    def deja_vue(self, cle: str) -> bool:
        return self.db.execute("SELECT 1 FROM offres WHERE cle = ?", (cle,)).fetchone() is not None

    def enregistrer(self, offre: Offre, jour: str | None = None) -> bool:
        """Enregistre l'offre. Renvoie True si elle est nouvelle."""
        jour = jour or date.today().isoformat()
        ligne = self.db.execute("SELECT source, autres_sources FROM offres WHERE cle = ?", (offre.cle,)).fetchone()
        if ligne:
            autres = set(json.loads(ligne[1] or "[]"))
            if offre.source != ligne[0]:
                autres.add(offre.source)
            self.db.execute("UPDATE offres SET derniere_vue = ?, autres_sources = ? WHERE cle = ?",
                            (jour, json.dumps(sorted(autres)), offre.cle))
            return False
        self.db.execute(
            "INSERT INTO offres (cle, source, source_id, url, titre, entreprise, lieu, contrat, score, raisons,"
            " publiee_le, vue_le, derniere_vue) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (offre.cle, offre.source, offre.source_id, offre.url, offre.titre, offre.entreprise, offre.lieu,
             offre.contrat, offre.score, json.dumps(offre.raisons, ensure_ascii=False), offre.publiee_le, jour, jour),
        )
        return True

    def valider(self) -> None:
        self.db.commit()
