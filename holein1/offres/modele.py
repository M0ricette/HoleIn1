"""Modèle commun à toutes les sources d'offres."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field, asdict

from holein1.offres.texte import normaliser


@dataclass
class Offre:
    source: str
    source_id: str
    url: str
    titre: str
    entreprise: str = ""
    lieu: str | None = None
    departement: str | None = None  # « 75 », « 93 »… quand on sait le déduire
    contrat: str | None = None  # CDI, CDD, Stage, Alternance, VIE, Freelance…
    salaire: str | None = None
    publiee_le: str | None = None  # AAAA-MM-JJ
    description: str = ""
    experience_min: int | None = None  # années, quand la source le donne
    secteur_public: bool = False
    deja_postule: str | None = None  # date de candidature trouvée dans le Google Sheet
    # Rempli par le scoring
    score: int = 0
    raisons: list[str] = field(default_factory=list)

    @property
    def cle(self) -> str:
        """Clé de dédoublonnage inter-sources : même intitulé chez le même employeur."""
        def propre(s: str) -> str:
            s = re.sub(r"\b[hf]\s*/\s*[hfx]\b|\b[hf]\s*-\s*[hf]\b", " ", normaliser(s))
            return " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())

        base = f"{propre(self.titre)}|{propre(self.entreprise)}"
        return hashlib.sha1(base.encode()).hexdigest()[:16]

    def vers_dict(self) -> dict:
        d = asdict(self)
        d["cle"] = self.cle
        return d
