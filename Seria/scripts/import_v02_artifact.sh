#!/usr/bin/env bash
# Import the latest successful Seria v0.2 GitHub Actions artifact without changing
# the paths already configured in .env.
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [[ ! -f .env ]]; then
  echo "ERROR: .env introuvable dans $ROOT" >&2
  exit 1
fi
if ! command -v gh >/dev/null 2>&1; then
  echo "ERROR: GitHub CLI (gh) est requis. Installe-le puis lance: gh auth login" >&2
  exit 1
fi
gh auth status >/dev/null

# .env is the user's own shell-style configuration file.
set -a
# shellcheck disable=SC1091
source .env
set +a

CHECKPOINT_REL="${SERIA_V02_CHECKPOINT:-checkpoints/seria-v02-fr.pt}"
TOKENIZER_REL="${SERIA_V02_TOKENIZER:-tokenizers/seria-bpe.json}"
BRANCH="${SERIA_IMPORT_BRANCH:-seria-v02-language-quality}"

case "$CHECKPOINT_REL$TOKENIZER_REL" in
  *..*) echo "ERROR: Les chemins du modèle ne doivent pas contenir '..'." >&2; exit 1 ;;
esac
[[ "$CHECKPOINT_REL" != /* && "$TOKENIZER_REL" != /* ]] || {
  echo "ERROR: Les chemins de .env doivent être relatifs au dossier Seria." >&2; exit 1;
}

RUN_ID="${SERIA_IMPORT_RUN_ID:-$(gh run list --workflow seria-v02.yml --branch "$BRANCH" --status success --limit 1 --json databaseId --jq '.[0].databaseId // empty')}"
if [[ -z "$RUN_ID" ]]; then
  echo "ERROR: Aucun workflow réussi trouvé sur la branche '$BRANCH'." >&2
  echo "Vérifie GitHub Actions ou définis SERIA_IMPORT_RUN_ID." >&2
  exit 1
fi

TMP="$(mktemp -d)"
BACKUP=""
cleanup() { rm -rf "$TMP"; }
trap cleanup EXIT

echo "Téléchargement de l'artefact du workflow $RUN_ID..."
gh run download "$RUN_ID" --dir "$TMP"

CHECKPOINT_SRC="$(find "$TMP" -type f -name 'seria-v02-fr.pt' -print -quit)"
TOKENIZER_SRC="$(find "$TMP" -type f -name 'seria-bpe.json' -print -quit)"
[[ -n "$CHECKPOINT_SRC" && -n "$TOKENIZER_SRC" ]] || {
  echo "ERROR: L'artefact ne contient pas seria-v02-fr.pt et seria-bpe.json." >&2
  find "$TMP" -maxdepth 4 -type f -print >&2
  exit 1
}

CHECKPOINT_DIR="$(dirname "$CHECKPOINT_REL")"
TOKENIZER_DIR="$(dirname "$TOKENIZER_REL")"
mkdir -p "$CHECKPOINT_DIR" "$TOKENIZER_DIR"

# Validate checkpoint/tokenizer compatibility before replacing the live files.
python - "$CHECKPOINT_SRC" "$TOKENIZER_SRC" <<'PY'
import sys
from seria.v02.inference import SeriaV02Runner
runner = SeriaV02Runner.from_checkpoint(sys.argv[1], sys.argv[2], device="cpu")
sample = runner.generate(
    "### SYSTEM\nTu es Seria, un assistant francophone clair et précis.\n"
    "### USER\nPrésente-toi en une phrase.\n### ASSISTANT\n",
    max_new_tokens=24,
    temperature=0.25,
    top_k=20,
)
if not sample.strip():
    raise SystemExit("Le checkpoint ne produit aucune sortie.")
print("Validation checkpoint/tokenizer : OK")
print("Génération de contrôle :", sample.replace("\n", " ")[:240])
PY

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
BACKUP="backups/v02-import-$STAMP"
mkdir -p "$BACKUP"
[[ ! -f "$CHECKPOINT_REL" ]] || cp -a "$CHECKPOINT_REL" "$BACKUP/checkpoint.previous.pt"
[[ ! -f "$TOKENIZER_REL" ]] || cp -a "$TOKENIZER_REL" "$BACKUP/tokenizer.previous.json"

install -m 0644 "$CHECKPOINT_SRC" "$CHECKPOINT_REL.tmp"
install -m 0644 "$TOKENIZER_SRC" "$TOKENIZER_REL.tmp"
mv -f "$CHECKPOINT_REL.tmp" "$CHECKPOINT_REL"
mv -f "$TOKENIZER_REL.tmp" "$TOKENIZER_REL"

# Keep evaluation material and provenance available without changing runtime paths.
mkdir -p artifacts/seria-v02-language-quality
for f in corpus-manifest.json heldout-instructions-test.jsonl heldout-pretraining-test.txt language-extension-manifest.json; do
  src="$(find "$TMP" -type f -name "$f" -print -quit)"
  [[ -z "$src" ]] || install -m 0644 "$src" "artifacts/seria-v02-language-quality/$f"
done

echo
echo "Import terminé."
echo "Checkpoint : $CHECKPOINT_REL"
echo "Tokenizer  : $TOKENIZER_REL"
echo "Sauvegarde : $BACKUP"
echo "Version    : Seria v0.2 (inchangée)"
echo "Redémarre ensuite le service Seria v0.2."
