# HoleIn1

Mon tableau de bord du matin : offres cyber, mails à traiter, veille et révisions au même endroit.

Chaque matin à 7h, un workflow GitHub Actions collecte ce qui compte pour ma recherche d'emploi en cybersécurité et prépare un récap prêt avant 8h. Le projet avance par modules, chacun testé avant le suivant.

| Module | État |
|---|---|
| Recherche d'offres | ✅ en place |
| Tri des mails | à venir |
| Veille cyber et topo d'entretien | à venir |
| Page privée, notes et to-do | à venir |
| Notions, ISO 27001, prépa entretiens | à venir |

## Recherche d'offres

Sept sources sont interrogées avec les requêtes de [`profil.yaml`](profil.yaml), filtrées sur l'Île-de-France quand le site le permet : Welcome to the Jungle via son index de recherche public, l'APEC, Choisir le service public, Emploi Territorial, HelloWork, France Travail et Talent.com. LinkedIn bloque les serveurs de GitHub, ses offres arriveront donc par les alertes mail avec le module de tri des mails.

La collecte se fait en deux temps pour rester légère avec les sites. Un premier tri sur l'intitulé écarte ce qui ne parle ni de cyber, ni de GRC, ni de protection des données, ni d'IT, puis la fiche complète n'est téléchargée que pour les offres restantes. Chaque offre reçoit ensuite un score local, sans appel à une IA, avec la liste des raisons qui l'expliquent : thème du poste, niveau demandé, type de contrat, lieu, secteur public. Les postes seniors ou demandant cinq ans d'expérience et plus sont plafonnés sous le seuil.

Les offres déjà vues sont mémorisées en SQLite pour que le récap ne remonte que les nouveautés. Les résultats sont écrits sur la branche `donnees` et affichés dans le résumé de chaque exécution.

### Lancer en local

```bash
pip install -r requirements.txt
python -m holein1.offres --essai                    # n'enregistre rien en base
python -m holein1.offres --sources wttj,csp --max-details 10
python -m pytest -q
```

Les réglages se font dans `profil.yaml` : requêtes, mots-clés et leurs points, seuil, contrats, exclusions.

### Secrets optionnels

`FT_CLIENT_ID` et `FT_CLIENT_SECRET` activent l'API officielle de France Travail, plus complète que les pages publiques. Ils se créent gratuitement sur francetravail.io et s'ajoutent dans Settings › Secrets and variables › Actions.

## Crédits

La logique de collecte des sites d'emploi est adaptée de [JobScout](https://github.com/latenightsbeats1208-pixel/jobscout), sous licence MIT.
