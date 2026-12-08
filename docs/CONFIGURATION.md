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

Secret `ANTHROPIC_API_KEY`, créé sur https://console.anthropic.com. Le modèle par défaut est Claude Haiku. Pour en changer, ajouter une *variable* (pas un secret) `LLM_MODEL`.

## 4. Google Sheet des candidatures

Le Sheet est lu par un compte de service Google, en lecture seule.

1. Sur https://console.cloud.google.com, créer un projet `holein1`.
2. **APIs et services › Bibliothèque** : activer *Google Sheets API*.
3. **IAM et administration › Comptes de service › Créer** : nom `holein1`, aucun rôle à ajouter.
4. Sur le compte créé : **Clés › Ajouter une clé › JSON**. Un fichier se télécharge.
5. Copier tout le contenu de ce fichier dans le secret `GOOGLE_SA_JSON`, puis supprimer le fichier de l'ordinateur.
6. Ouvrir le Sheet, **Partager** avec l'adresse du compte de service (`holein1@….iam.gserviceaccount.com`), en *Lecteur*.
7. Secret `CANDIDATURES_SHEET_ID` : l'identifiant du Sheet, la longue chaîne entre `/d/` et `/edit` dans son adresse.

Le Sheet doit avoir une ligne d'en-tête avec au moins la colonne *Structure*. Les colonnes *Nom du poste*, *Lien du poste*, *Date de candidature* et *Statut* sont utilisées quand elles existent, dans tous les onglets.

## 5. France Travail, facultatif

`FT_CLIENT_ID` et `FT_CLIENT_SECRET`, créés gratuitement sur https://francetravail.io, activent l'API officielle, plus complète que les pages publiques.

## Vérifier

Onglet **Actions › Récap du matin › Run workflow**, en cochant *Relancer même si le récap du jour existe déjà*. Le résumé de l'exécution n'affiche que des chiffres ; le détail est dans `HoleIn1-donnees`.
