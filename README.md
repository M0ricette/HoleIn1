# HoleIn1

Mon tableau de bord du matin : offres cyber, mails à traiter, veille et révisions au même endroit.

Chaque matin à 7h, un workflow GitHub Actions collecte ce qui compte pour ma recherche d'emploi en cybersécurité et prépare un récap prêt avant 8h. Le projet avance par modules, chacun testé avant le suivant.

| Module | État |
|---|---|
| Recherche d'offres | ✅ en place |
| Tri des mails | ✅ en place |
| Veille cyber et topo d'entretien | ✅ en place |
| Site privé, notes et to-do | ✅ en place |
| Notions, ISO 27001, prépa entretiens | à venir |

## Recherche d'offres

Sept sources sont interrogées avec les requêtes de [`profil.yaml`](profil.yaml), filtrées sur l'Île-de-France quand le site le permet : Welcome to the Jungle via son index de recherche public, l'APEC, Choisir le service public, Emploi Territorial, HelloWork, France Travail et Talent.com. LinkedIn bloque les serveurs de GitHub : ses offres, comme celles d'Indeed, arrivent par les alertes mail que lit le module suivant.

La collecte se fait en deux temps pour rester légère avec les sites. Un premier tri sur l'intitulé écarte ce qui ne parle ni de cyber, ni de GRC, ni de protection des données, ni d'IT, puis la fiche complète n'est téléchargée que pour les offres restantes. Chaque offre reçoit ensuite un score local, sans appel à une IA, avec la liste des raisons qui l'expliquent : thème du poste, niveau demandé, type de contrat, lieu, secteur public. Les postes seniors ou demandant cinq ans d'expérience et plus sont plafonnés sous le seuil.

Les offres déjà vues sont mémorisées en SQLite pour que le récap ne remonte que les nouveautés, et celles qui figurent déjà dans mon suivi des candidatures sont signalées pour ne pas postuler deux fois.

## Tri des mails

Gmail est lu par IMAP en lecture seule, depuis le passage de la veille : aucun mail n'est marqué comme lu, déplacé ni supprimé. Les alertes LinkedIn et Indeed sont transformées en offres et passent par le même score que les autres sources. Le reste est classé par Claude en réponses de recruteurs, actions à faire et simple information, avec pour chacun un résumé, l'action à mener et une échéance s'il y en a une. Une réponse de recruteur est reliée à la candidature correspondante, et le suivi est mis à jour tout seul quand il n'y a aucun doute : refus, entretien, ou accusé de réception d'une candidature pas encore notée. Ce suivi est un simple fichier CSV qui s'ouvre dans Excel.

Le contenu des mails est traité comme une donnée non fiable : il est passé au modèle entre balises dont il ne peut pas sortir, le modèle n'a aucun outil et sa réponse est validée champ par champ avant d'être gardée. Un mail piégé peut au pire être mal rangé.

## Veille cyber

Une douzaine de flux sont lus chaque matin : le CERT-FR, Le Monde Informatique, ZATAZ, Numerama, la CNIL, BleepingComputer, The Hacker News, The Record, SecurityWeek, Krebs on Security et Dark Reading, ainsi que le catalogue de la CISA des failles réellement exploitées. Les articles qui parlent du même événement sont regroupés, puis Claude retient les sujets qui comptent et rédige un topo d'entretien : un paragraphe d'une minute, à la première personne, pour répondre à « quelle actualité cyber vous a marqué récemment ? », avec la relance probable du recruteur et les notions à maîtriser. Tous les topos sont gardés pour réviser avant un entretien.

Comme pour les mails, le texte des articles est une donnée non fiable : le modèle ne désigne les articles que par leur numéro, si bien que les liens affichés sont toujours ceux des flux.

## Site privé

Une seule page à ouvrir le matin, publiée sur Cloudflare Pages après chaque récap : le topo du jour, les mails à traiter, les meilleures offres, la to-do et les notes. Quand je clique sur « Candidater » puis reviens sur la page, elle me demande si j'ai postulé et ajoute la ligne au suivi avec la date. Le suivi se modifie depuis le site et se télécharge en CSV ou en Excel, le fichier .xlsx étant écrit dans le navigateur sans bibliothèque externe.

Tout passe par une fonction Cloudflare qui exige une session signée : pages, données et API. L'écriture n'accepte que trois fichiers, exige un en-tête maison et la même origine, et la politique de sécurité du contenu n'autorise que les scripts du site. Le texte venu des mails et des offres est toujours échappé avant affichage.

## Confidentialité

Ce repo ne contient que du code. Les données, c'est-à-dire mails triés, candidatures et récaps, vont dans un repo privé séparé, et le résumé public de chaque exécution n'affiche que des chiffres. La mise en place des accès est décrite dans [`docs/CONFIGURATION.md`](docs/CONFIGURATION.md).

## Lancer en local

```bash
pip install -r requirements.txt
python -m holein1.offres --essai                    # n'enregistre rien en base
python -m holein1.offres --sources wttj,csp --max-details 10
python -m holein1.mails                             # demande GMAIL_USER et GMAIL_APP_PASSWORD
python -m holein1.veille                            # Claude facultatif : ANTHROPIC_API_KEY
python -m pytest -q
```

Les réglages se font dans `profil.yaml` : requêtes, mots-clés et leurs points, seuil, contrats, exclusions.

## Crédits

La logique de collecte des sites d'emploi est adaptée de [JobScout](https://github.com/latenightsbeats1208-pixel/jobscout), sous licence MIT.
