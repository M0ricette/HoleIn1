# Configuration

Tout se règle dans **Settings › Secrets and variables › Actions** du repo HoleIn1. Aucun secret n'est jamais écrit dans le code ni dans les journaux.

## 1. Repo de données privé

Le code est public, les données ne le sont pas : mails triés, candidatures et récap des offres vont dans un repo privé.

1. Créer un repo **privé** nommé `HoleIn1-donnees`, en cochant « Add a README » pour qu'il ne soit pas vide.
2. Créer un jeton : **Settings › Developer settings › Personal access tokens › Fine-grained tokens › Generate new token**.
   - Repository access : *Only select repositories* › `HoleIn1-donnees`
   - Permissions › Repository › **Contents : Read and write**
   - Expiration : un an
3. Dans HoleIn1, ajouter le secret `DONNEES_TOKEN` avec ce jeton.

Au premier passage, l'historique des offres de l'ancienne branche publique `donnees` est repris automatiquement. Cette branche peut ensuite être supprimée.

## 2. Gmail, en lecture seule

L'accès se fait par IMAP avec un mot de passe d'application, révocable à tout moment. La boîte est ouverte en lecture seule : aucun mail n'est marqué comme lu, déplacé ni supprimé.

1. La validation en deux étapes doit être active sur le compte Google.
2. Créer un mot de passe d'application sur https://myaccount.google.com/apppasswords, nommé `HoleIn1`.
3. Secrets : `GMAIL_USER` (l'adresse Gmail) et `GMAIL_APP_PASSWORD` (les 16 caractères, sans espaces).

## 3. Claude

Secret `ANTHROPIC_API_KEY`, créé sur https://console.anthropic.com. Le modèle par défaut est Claude Haiku. Pour en changer, ajouter une *variable* (pas un secret) `LLM_MODEL`. La veille cyber utilise Claude Sonnet, modifiable par la variable `VEILLE_MODEL`.

## 4. Suivi des candidatures

Les candidatures sont suivies dans `candidatures.csv`, à la racine du repo `HoleIn1-donnees`. Le tri des mails le tient à jour quand une réponse ne laisse aucun doute : refus, invitation à un entretien, accusé de réception d'une candidature pas encore notée. La recherche d'offres s'en sert pour signaler les offres déjà postulées. Le fichier s'ouvre directement dans Excel.

Pour l'amorcer avec un suivi existant tenu dans Google Sheets :

1. Dans le Sheet, ouvrir l'onglet à reprendre, puis **Fichier › Télécharger › Valeurs séparées par des virgules (.csv)**.
2. Renommer le fichier téléchargé en `candidatures.csv`.
3. Dans `HoleIn1-donnees`, **Add file › Upload files**, déposer le fichier et valider.

Seule la colonne *Structure* est obligatoire. *Statut*, *Date de candidature*, *Nom du poste* et *Lien du poste* sont utilisées quand elles existent ; les autres colonnes sont conservées telles quelles.

## 5. France Travail, facultatif

`FT_CLIENT_ID` et `FT_CLIENT_SECRET`, créés gratuitement sur https://francetravail.io, activent l'API officielle, plus complète que les pages publiques.

## 6. Site privé

Le site est publié sur Cloudflare Pages après chaque récap. Toutes ses pages, ses données et son API passent par une fonction qui exige une session : sans mot de passe, seule la page de connexion répond. Le suivi des candidatures, les notes et la to-do modifiés depuis le site sont écrits directement dans `HoleIn1-donnees`, avec le jeton `DONNEES_TOKEN`.

1. Créer un compte gratuit sur https://dash.cloudflare.com/sign-up.
2. **Profil › API Tokens › Create Token › Custom token** : permission *Account › Cloudflare Pages › Edit*, sur son compte. Secret `CLOUDFLARE_API_TOKEN`.
3. L'identifiant du compte, visible dans l'adresse du tableau de bord (`dash.cloudflare.com/<identifiant>`) : secret `CLOUDFLARE_ACCOUNT_ID`.
4. Secret `SITE_PASSWORD` : une phrase de passe d'au moins quatre ou cinq mots, propre à ce site.

Le workflow *Publier le site* crée le projet au premier passage et affiche l'adresse du site, en `.pages.dev`. Changer `SITE_PASSWORD` ferme toutes les sessions ouvertes.

## Vérifier

Onglet **Actions › Récap du matin › Run workflow**, en cochant *Relancer même si le récap du jour existe déjà*. Le résumé de l'exécution n'affiche que des chiffres ; le détail est dans `HoleIn1-donnees`.
