#!/usr/bin/env bash
# Publie le site sur Cloudflare Pages : données du jour, secrets du site, puis déploiement.
# Appelé par les workflows depuis la racine du repo, avec les données dans ./donnees.
set -euo pipefail
PROJET="${CF_PAGES_PROJET:-holein1}"
WRANGLER="npx --yes wrangler@4"

if [ ${#SITE_PASSWORD} -lt 12 ]; then
  echo "::error::Le secret SITE_PASSWORD doit faire au moins 12 caractères." >&2
  exit 1
fi

python -m holein1.site --donnees donnees --sortie site/public/data

# Polices sous licence libre (OFL), prises sur npm à chaque publication plutôt que stockées dans le repo
polices=$(mktemp -d)
npm install --silent --no-save --prefix "$polices" @fontsource-variable/bricolage-grotesque@5.3.1 @fontsource-variable/literata@5.3.1
mkdir -p site/public/fonts
cp "$polices/node_modules/@fontsource-variable/bricolage-grotesque/files/bricolage-grotesque-latin-standard-normal.woff2" site/public/fonts/bricolage.woff2
cp "$polices/node_modules/@fontsource-variable/literata/files/literata-latin-standard-normal.woff2" site/public/fonts/literata.woff2
cp "$polices/node_modules/@fontsource-variable/literata/files/literata-latin-standard-italic.woff2" site/public/fonts/literata-italique.woff2

cd site
# Le projet est créé au premier passage ; ensuite la commande échoue sans conséquence
$WRANGLER pages project create "$PROJET" --production-branch main >/dev/null 2>&1 || true

# Secrets lus par les fonctions du site, passés par un fichier temporaire jamais affiché
secrets=$(mktemp --suffix=.json)
trap 'rm -f "$secrets"' EXIT
python - "$secrets" <<'PY'
import json, os, sys
json.dump({"SITE_PASSWORD": os.environ["SITE_PASSWORD"], "GH_TOKEN": os.environ["DONNEES_TOKEN"],
           "DONNEES_REPO": os.environ["DONNEES_REPO"]}, open(sys.argv[1], "w"))
PY
$WRANGLER pages secret bulk "$secrets" --project-name "$PROJET" >/dev/null

$WRANGLER pages deploy public --project-name "$PROJET" --branch main --commit-dirty=true
