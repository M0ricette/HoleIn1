from pathlib import Path

import pytest

from holein1.offres.modele import Offre
from holein1.offres.scoring import charger_profil, scorer, pertinente_sur_titre, experience_demandee
from holein1.offres.sources import csp, emploi_territorial, wttj, apec
from holein1.offres.stockage import Stockage
from holein1.offres.texte import departement, normaliser, date_iso
from holein1.offres.rapport import rapport_markdown

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def profil():
    return charger_profil()


def offre(**kw):
    base = dict(source="test", source_id="1", url="https://x", titre="", entreprise="ACME")
    base.update(kw)
    return Offre(**base)


# --- texte ---------------------------------------------------------------

@pytest.mark.parametrize("lieu,attendu", [
    ("Paris - 75", "75"), ("Val de Marne (94)", "94"), ("79 AV DE LATTRE 94000 CRETEIL", "94"),
    ("Fontenay-sous-Bois - 94", "94"), ("La Défense", "92"), ("Saint-Ouen", "93"),
    ("Bouches du Rhône (13)", "13"), ("Lyon 69003", "69"), ("Quelque part", None),
])
def test_departement(lieu, attendu):
    assert departement(lieu) == attendu


def test_normaliser_et_dates():
    assert normaliser("  Sécurité   des SI ") == "securite des si"
    assert date_iso("2026-12-07T22:07:02.000+0000") == "2026-12-07"
    assert date_iso("01/12/2026") == "2026-12-01"


@pytest.mark.parametrize("texte,attendu", [
    ("vous justifiez de 5 ans d'experience minimum", 5),
    ("une premiere experience de 1 a 2 ans d'experience", 1),
    ("au moins 3 ans dans un poste similaire", 3),
    ("debutant accepte", None),
])
def test_experience(texte, attendu):
    assert experience_demandee(texte) == attendu


# --- scoring -------------------------------------------------------------

def test_offre_ideale_passe_le_seuil(profil):
    o = scorer(offre(titre="Consultant GRC cybersécurité junior H/F", contrat="CDI", departement="92",
                     description="Accompagner nos clients sur ISO 27001, RGPD et NIS2. Jeune diplômé accepté."), profil)
    assert o.score >= 80
    assert "Île-de-France" in o.raisons and "ouvert aux juniors" in o.raisons


def test_senior_et_hors_idf_penalises(profil):
    o = scorer(offre(titre="Senior Security Manager", contrat="CDI", departement="69",
                     description="10 ans d'expérience en cybersécurité"), profil)
    assert o.score < profil.seuil


def test_alternance_et_exclusions(profil):
    assert scorer(offre(titre="Alternance cybersécurité"), profil).score == 0
    assert scorer(offre(titre="Agent de sécurité incendie SSIAP"), profil).score == 0
    o = scorer(offre(titre="Analyste cybersécurité", contrat="Alternance", departement="75"), profil)
    assert o.score < profil.seuil


def test_experience_wttj_prioritaire(profil):
    o = scorer(offre(titre="Ingénieur cybersécurité", contrat="CDI", departement="75", experience_min=7), profil)
    assert any("7 ans" in r for r in o.raisons)


def test_prefiltre_titre(profil):
    assert pertinente_sur_titre(offre(titre="Chargé de conformité RGPD", departement="75"), profil)
    assert not pertinente_sur_titre(offre(titre="Comptable fournisseurs", departement="75"), profil)
    assert not pertinente_sur_titre(offre(titre="Analyste SOC", departement="31"), profil)
    assert not pertinente_sur_titre(offre(titre="Technico-commercial cybersécurité"), profil)


def test_mot_court_sans_faux_positif(profil):
    # « ssi » ne doit pas matcher « ssiap », « cert » ne doit pas matcher « certification »
    assert not pertinente_sur_titre(offre(titre="Responsable certification qualité"), profil)


# --- sources -------------------------------------------------------------

def test_csp_liste_et_detail(profil):
    offres = csp.parser_liste((FIX / "csp_liste.html").read_text(encoding="utf-8"))
    assert len(offres) == 2
    o = offres[0]
    assert o.titre == "Ingénieur(e) en cybersécurité"
    assert o.source_id == "2026-2486212"
    assert o.departement == "94" and o.publiee_le == "2026-12-01"
    assert o.entreprise.startswith("Direction Interdépartementale")
    csp.completer_depuis_html(o, (FIX / "csp_detail.html").read_text(encoding="utf-8"))
    assert "EBIOS" in o.description and o.contrat == "Contractuel"
    assert offres[1].departement == "13"
    assert scorer(o, profil).score >= profil.seuil


def test_emploi_territorial_liste():
    offres = emploi_territorial.parser_liste((FIX / "et_liste.html").read_text(encoding="utf-8"))
    assert [o.departement for o in offres] == ["95", "93"]
    assert offres[0].url == "https://www.emploi-territorial.fr/offre/o095260804000323-responsable-securite-systemes-information"
    assert offres[0].entreprise == "Mairie de ARGENTEUIL" and offres[0].publiee_le == "2026-12-07"
    assert offres[1].contrat == "Remplacement"


def test_wttj_hit():
    o = wttj.hit_vers_offre({
        "objectID": "abc", "slug": "analyste-cyber_paris", "name": "Analyste cybersécurité",
        "organization": {"name": "Oaklen", "slug": "oaklen"}, "contract_type": "full_time",
        "offices": [{"city": "Paris", "state": "Ile-de-France", "country_code": "FR"}],
        "summary": "<p>Rejoignez notre <b>SOC</b></p>", "key_missions": ["Analyse", "Réponse"],
        "experience_level_minimum": 1, "published_at": "2026-12-05T06:30:03Z",
    })
    assert o.url == "https://www.welcometothejungle.com/fr/companies/oaklen/jobs/analyste-cyber_paris"
    assert o.contrat == "CDI" and o.departement == "75" and o.experience_min == 1
    assert "SOC" in o.description and "<b>" not in o.description


def test_apec_resultat():
    o = apec.resultat_vers_offre({"numeroOffre": "179947028W", "intitule": "Consultant cybersécurité F/H",
                                  "nomCommercial": "BLUE SOFT", "lieuTexte": "Fontenay-sous-Bois - 94",
                                  "typeContrat": 101888, "datePublication": "2026-12-07T22:07:02.000+0000",
                                  "salaireTexte": "40 - 45 k€ brut annuel", "texteOffre": "..."})
    assert o.contrat == "CDI" and o.departement == "94" and o.entreprise == "BLUE SOFT"
    assert o.url.endswith("/detail-offre/179947028W")


# --- stockage et rapport -------------------------------------------------

def test_stockage_dedoublonne(tmp_path):
    st = Stockage(tmp_path / "o.db")
    a = offre(titre="Analyste SOC (H/F)", source="wttj")
    b = offre(titre="analyste soc", source="apec", source_id="2")
    assert st.enregistrer(a, "2026-12-08") is True
    assert st.enregistrer(b, "2026-12-09") is False


def test_rapport():
    md = rapport_markdown({"jour": "2026-12-08", "bilan": {"wttj": {"vues": 3, "candidates": 1, "details": 0, "erreurs": [], "duree_s": 1}},
                           "offres": [{**offre(titre="Analyste SOC", score=70, raisons=["CDI"]).vers_dict(), "nouvelle": True}]})
    assert "1 nouvelle(s)" in md and "[Analyste SOC](https://x)" in md


# --- pipeline complet avec une source factice ------------------------------

def test_pipeline(tmp_path, monkeypatch):
    from holein1.offres import __main__ as m
    from holein1.offres.sources import Source

    class Factice(Source):
        nom = "factice"
        pages = 1

        def lister(self, session, requete, page):
            return [offre(source_id="a", titre="Analyste SOC junior", contrat="CDI", departement="75"),
                    offre(source_id="b", titre="Comptable", contrat="CDI", departement="75")]

        def completer(self, session, o):
            o.description = "Surveillance SIEM, sensibilisation au phishing."
            return o

    class EnPanne(Source):
        nom = "panne"

        def lister(self, session, requete, page):
            raise ConnectionError("refus")

    monkeypatch.setattr(m, "toutes_les_sources", lambda: [Factice(), EnPanne()])
    monkeypatch.setattr(m, "pause", lambda *a, **k: None)
    assert m.main(["--sortie", str(tmp_path)]) == 0
    jour = next((tmp_path / "offres").glob("*.json"))
    data = __import__("json").loads(jour.read_text(encoding="utf-8"))
    assert [o["titre"] for o in data["offres"]] == ["Analyste SOC junior"]
    assert data["offres"][0]["nouvelle"] is True
    assert data["bilan"]["panne"]["erreurs"]
    # Deuxième passage le même jour : plus rien de nouveau
    m.main(["--sortie", str(tmp_path)])
    data = __import__("json").loads(jour.read_text(encoding="utf-8"))
    assert data["offres"][0]["nouvelle"] is False


def test_talent_et_francetravail():
    from holein1.offres.sources import talent, francetravail
    o = talent.parser_liste((FIX / "talent_liste.html").read_text(encoding="utf-8"))[0]
    assert o.url == "https://fr.talent.com/view?id=645841990674685960"
    assert o.entreprise == "Ingérop" and o.departement == "93" and o.publiee_le == "2026-11-13"
    assert "Voir plus" not in o.description
    ft = francetravail.parser_liste((FIX / "ft_liste.html").read_text(encoding="utf-8"))
    assert len(ft) == 2 and ft[0].departement == "94" and ft[0].contrat == "CDI" and ft[0].entreprise == "AISI"


def test_corrections_premier_passage(profil):
    from holein1.offres.__main__ import contrat_normalise
    from holein1.offres.rapport import rapport_markdown
    assert contrat_normalise("FULL_TIME") is None and contrat_normalise("Profession libérale") == "Freelance"
    assert contrat_normalise("CDI") == "CDI"
    assert scorer(offre(titre="Responsable Cybersécurité GRC - Paris", contrat="CDI", departement="75"), profil).score < profil.seuil
    assert scorer(offre(titre="Ingénieur Avant Vente Cybersécurité", departement="75"), profil).score == 0
    assert scorer(offre(titre="Consultant GRC Cybersécurité - Freelance", departement="75"), profil).score == 0
    md = rapport_markdown({"jour": "j", "bilan": {}, "offres": [
        {**offre(titre=f"Analyste SOC {i}", score=70).vers_dict(), "nouvelle": True} for i in range(30)]})
    assert "5 autres nouveautés" in md


def test_source_bloquee_abandonnee_vite(monkeypatch):
    import requests
    from holein1.offres import __main__ as m
    from holein1.offres.sources import Source
    appels = []

    class Bloquee(Source):
        nom = "bloquee"

        def lister(self, session, requete, page):
            appels.append(requete)
            rep = requests.Response()
            rep.status_code = 403
            raise requests.HTTPError(response=rep)

    monkeypatch.setattr(m, "pause", lambda *a, **k: None)
    _, bilan = m.collecter([Bloquee()], charger_profil(), None, 0)
    assert len(appels) == 1 and len(bilan["bloquee"]["erreurs"]) == 1
