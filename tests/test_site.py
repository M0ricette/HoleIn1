import json

from holein1.site.__main__ import construire, main


def ecrire(chemin, donnees):
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(donnees), encoding="utf-8")


def test_recap_du_site(tmp_path):
    d = tmp_path / "donnees"
    ecrire(d / "offres" / "2099-12-07.json", {"jour": "2099-12-07", "offres": [], "bilan": {}})
    ecrire(d / "offres" / "2099-12-08.json", {"jour": "2099-12-08", "bilan": {"wttj": {"vues": 3, "erreurs": ["x"]}},
                                              "offres": [{"cle": "a", "titre": "Analyste SOC", "score": 70,
                                                          "description": "longue description inutile au site"}]})
    mail = {"cle": "m1", "sujet": "Entretien", "tri": {"categorie": "recruteur"}}
    ecrire(d / "mails" / "2099-12-07.json", {"mails": [mail]})
    ecrire(d / "mails" / "2099-12-08.json", {"mails": [mail, {"cle": "m2", "sujet": "Autre", "tri": {}}]})
    ecrire(d / "veille" / "2099-12-08.json", {"jour": "2099-12-08", "topo": {"titre": "T"}})
    ecrire(d / "veille" / "topos.json", [{"jour": "2099-12-08", "titre": "T"}])
    r = construire(d)
    assert r["jour"] == "2099-12-08" and r["offres"][0]["titre"] == "Analyste SOC"
    assert "description" not in r["offres"][0] and r["sources_offres"] == {"wttj": {"vues": 3, "erreurs": 1}}
    assert [m["cle"] for m in r["mails"]] == ["m2", "m1"]  # le plus récent d'abord, sans doublon
    assert r["veille"]["topo"]["titre"] == "T" and len(r["topos"]) == 1

    assert main(["--donnees", str(d), "--sortie", str(tmp_path / "site")]) == 0
    assert json.loads((tmp_path / "site" / "recap.json").read_text(encoding="utf-8"))["jour"] == "2099-12-08"


def test_recap_sans_donnees(tmp_path):
    r = construire(tmp_path)
    assert r == {"jour": None, "offres": [], "sources_offres": {}, "mails": [], "veille": None, "topos": []}
