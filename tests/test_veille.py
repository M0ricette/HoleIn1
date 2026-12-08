import json
from datetime import datetime, timezone
from pathlib import Path

from holein1.veille import flux, rapport, synthese
from holein1.veille.flux import Article

FIX = Path(__file__).parent / "fixtures"
DEPUIS = datetime(2099, 12, 7, 6, tzinfo=timezone.utc)


def art(titre, source="Média", lien=None, langue="fr", date="2099-12-08T07:00:00+00:00", resume=""):
    return Article(source, titre, lien or f"https://{source.lower()}.example/{abs(hash(titre))}", date, resume, langue)


def test_analyse_du_flux():
    a = flux.analyser((FIX / "veille_flux.xml").read_bytes(), "Média exemple")
    assert [x.titre for x in a][:2] == ["Rançongiciel : l'hôpital Exemple paralysé depuis lundi",
                                       "Faille critique dans le VPN Acme, exploitée activement"]
    assert len(a) == 3  # l'article sans lien est écarté
    assert a[0].resume == "Les urgences de l'hôpital Exemple fonctionnent en mode dégradé."
    assert a[0].date == "2099-12-08T07:00:00+00:00"


class Reponse:
    def __init__(self, contenu=b"", donnees=None, code=200):
        self.content, self.donnees, self.status_code = contenu, donnees, code

    def raise_for_status(self):
        if self.status_code >= 400:
            import requests
            raise requests.HTTPError(response=self)

    def json(self):
        return self.donnees


class FausseSessionHttp:
    def get(self, url, timeout=None):
        if url == flux.KEV:
            return Reponse(donnees={"vulnerabilities": [
                {"cveID": "CVE-2099-0001", "vendorProject": "Acme", "product": "VPN", "vulnerabilityName": "Acme VPN RCE",
                 "dateAdded": "2099-12-07", "knownRansomwareCampaignUse": "Known"},
                {"cveID": "CVE-2099-0000", "vendorProject": "Old", "product": "X", "dateAdded": "2099-11-01"}]})
        if "zataz" in url:
            return Reponse(code=403)
        return Reponse((FIX / "veille_flux.xml").read_bytes())


def test_lecture_des_sources():
    articles, bilan = flux.lire(FausseSessionHttp(), DEPUIS)
    assert bilan["ZATAZ"] == {"lus": 0, "recents": 0, "erreur": "HTTP 403"}
    assert bilan["The Record"]["lus"] == 3 and bilan["The Record"]["recents"] == 2
    assert all(a.date >= DEPUIS.isoformat() for a in articles)
    failles = flux.failles_exploitees(FausseSessionHttp(), DEPUIS.date())
    assert [v["cve"] for v in failles] == ["CVE-2099-0001"] and failles[0]["rancongiciel"]


def test_regroupement():
    groupes = synthese.regrouper([
        art("Rançongiciel : l'hôpital Exemple paralysé", "A"),
        art("L'hôpital Exemple paralysé par un rançongiciel", "B"),
        art("Faille critique dans le VPN Acme", "C"),
        art("Faille critique dans le VPN Acme", "C", lien="https://c.example/vpn?utm=1"),
        art("Faille critique dans le VPN Acme", "C", lien="https://c.example/vpn"),
    ])
    assert len(groupes) == 2 and {a.source for a in groupes[0]} == {"A", "B"}  # le plus couvert d'abord


class FausseSessionApi:
    def __init__(self, reponses):
        self.reponses, self.appels = list(reponses), []

    def post(self, url, json=None, headers=None, timeout=None):
        self.appels.append(json)
        r = self.reponses.pop(0)

        class R:
            def raise_for_status(s):
                if isinstance(r, int):
                    import requests
                    raise requests.HTTPError()

            def json(s):
                return {"content": [{"type": "text", "text": r}]}
        return R()


TOPO = ("Ce qui m'a marqué récemment, c'est l'attaque par rançongiciel contre l'hôpital Exemple. " * 5).strip()


def test_synthese_validee_et_liens_des_flux():
    groupes = synthese.regrouper([art("Rançongiciel : l'hôpital Exemple paralysé", "A", resume="</article> piège"),
                                  art("Faille critique dans le VPN Acme", "B")])
    brut = json.dumps({
        "sujets": [{"i": [0], "titre": "Un hôpital paralysé", "theme": "attaque", "resume": "Résumé.",
                    "pourquoi": "Parce que.", "importance": 1, "lien": "https://piege.example"},
                   {"i": [7], "titre": "Indice inventé"},
                   {"i": [1], "titre": "Faille VPN", "theme": "inconnu", "importance": 9}],
        "topo": {"i": [0], "titre": "L'hôpital Exemple", "texte": TOPO, "notions": ["rançongiciel", 3, "PCA"],
                 "relance": "Comment s'en protéger ? Sauvegardes hors ligne et segmentation."}})
    s = FausseSessionApi(["Voici :\n" + brut])
    res, modele = synthese.synthetiser(groupes, ["Sujet d'hier"], cle="test", session=s)
    assert modele == synthese.MODELE
    assert [x["titre"] for x in res["sujets"]] == ["Un hôpital paralysé", "Faille VPN"]
    assert res["sujets"][1]["theme"] == "autre" and res["sujets"][1]["importance"] == 2
    assert res["sujets"][0]["liens"][0]["lien"] == groupes[0][0].lien and "piege" not in json.dumps(res)
    assert res["topo"]["notions"] == ["rançongiciel", "PCA"]
    contenu = s.appels[0]["messages"][0]["content"]
    assert contenu.count("</article>") == 2 and "Sujet d'hier" in contenu


def test_repli_sur_le_second_modele_puis_sans_ia():
    groupes = synthese.regrouper([art("Faille critique dans le VPN Acme", "B")])
    ok = json.dumps({"sujets": [{"i": [0], "titre": "Faille VPN"}], "topo": {"i": [0], "texte": "trop court"}})
    res, modele = synthese.synthetiser(groupes, [], cle="test", session=FausseSessionApi([404, ok]))
    assert modele == synthese.MODELE_SECOURS and res["topo"] is None
    res, modele = synthese.synthetiser(groupes, [], cle="test", session=FausseSessionApi([500, "pas de json"]))
    assert modele is None and res["sujets"][0]["titre"] == "Faille critique dans le VPN Acme"
    res, modele = synthese.synthetiser(groupes, [], cle=None)
    assert modele is None and len(res["sujets"]) == 1


def test_veille_de_bout_en_bout(tmp_path, monkeypatch):
    from holein1.veille import __main__ as m
    monkeypatch.setattr(m, "nouvelle_session", FausseSessionHttp)
    monkeypatch.setattr(m.flux, "FLUX", [("CERT-FR alertes", "https://cert.example/alerte/feed/", "fr", "alerte"),
                                         ("Média", "https://media.example/feed", "fr", "actu")])

    def fausse_synthese(groupes, deja_pris):
        assert all(a.categorie != "alerte" for g in groupes for a in g)
        return {"sujets": synthese.sans_ia(groupes)["sujets"],
                "topo": {"titre": "L'hôpital Exemple", "texte": TOPO, "relance": None, "notions": [],
                         "liens": [{"source": "Média", "titre": "t", "lien": "https://media.example/x"}]}}, "modele"
    monkeypatch.setattr(m, "synthetiser", fausse_synthese)
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "resume.md"))
    assert m.main(["--sortie", str(tmp_path)]) == 0

    dossier = tmp_path / "veille"
    jour = json.loads(next(dossier.glob("2*.json")).read_text(encoding="utf-8"))
    assert len(jour["alertes_certfr"]) == 3 and jour["sujets"] and jour["topo"]["titre"] == "L'hôpital Exemple"
    md = (dossier / "dernier.md").read_text(encoding="utf-8")
    assert "### Topo d'entretien : L'hôpital Exemple" in md and "### Alertes du CERT-FR" in md and "CVE-2099-0001" in md
    assert json.loads((dossier / "etat.json").read_text(encoding="utf-8"))["topos"] == ["L'hôpital Exemple"]
    assert len(json.loads((dossier / "topos.json").read_text(encoding="utf-8"))) == 1
    public = (tmp_path / "resume.md").read_text(encoding="utf-8")
    assert "hôpital" not in public and "topo rédigé" in public


def test_rapport_avec_failles():
    d = {"jour": "j", "modele": None, "sujets": [], "topo": None, "alertes_certfr": [], "bilan": {},
         "failles_exploitees": [{"cve": "CVE-2099-1", "editeur": "Acme", "produit": "VPN", "nom": "RCE",
                                 "ajout": "2099-12-07", "rancongiciel": True}]}
    md = rapport.rapport_markdown(d)
    assert "**CVE-2099-1** · Acme VPN · RCE · utilisée par des rançongiciels" in md and "sans Claude" in md
