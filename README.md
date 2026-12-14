# Seria v0.2 — entraînement from scratch

Seria est un petit Transformer decoder-only entraîné **sans poids préentraînés**. Cette base vise un prototype pédagogique de génération en français et de code, sur Google Colab avec une Tesla T4 (16 Go).

## Configuration cible

- Environ 29,3 M paramètres (calculés automatiquement).
- 8 couches, dimension 512, 8 têtes, SwiGLU, RoPE, RMSNorm.
- Vocabulaire BPE 8 192, contexte 4 096.
- PyTorch, SDPA, AMP FP16 sur CUDA.
- Préentraînement causal puis instruction tuning avec masquage de la loss sur le prompt.

> Important : le corpus actuel (environ 4,16 M mots estimés et 234 exemples d'instructions) est trop petit pour obtenir un assistant de code robuste. Le premier objectif est de valider le pipeline, pas de prétendre à des performances comparables aux grands modèles.

## Arborescence des données attendue

Place les données fusionnées dans `data/fr/combined/` :

- `pretraining-train.txt`
- `pretraining-validation.txt`
- `pretraining-test.txt`
- `instructions-train.jsonl`
- `instructions-validation.jsonl`
- `instructions-test.jsonl`

Les JSONL peuvent utiliser `prompt` + `completion`, `instruction` + `output/response`, `question` + `answer`, ou `messages` avec rôles user/assistant. Les exemples non interprétables provoquent une erreur explicite.

## Google Colab

1. Ouvre un notebook Colab et sélectionne **T4 GPU** si disponible.
2. Clone le dépôt et installe les dépendances :

```bash
!git clone -b seria-v0.2-training https://github.com/RonGarok/MindCode.git
%cd MindCode
!pip install -r requirements.txt
```

3. Monte Drive et copie/lie tes données. Exemple :

```python
from google.colab import drive
drive.mount('/content/drive')
!mkdir -p data/fr
!ln -s /content/drive/MyDrive/Seria/combined data/fr/combined
```

4. Vérifie le GPU et le corpus :

```bash
!python scripts/audit_dataset.py --data-dir data/fr/combined
```

5. Entraîne le tokenizer **uniquement sur le train** :

```bash
!python -m seria.tokenizer train --input data/fr/combined/pretraining-train.txt --output artifacts/tokenizer.json --vocab-size 8192
```

6. Lance les tests puis un petit essai :

```bash
!python -m unittest discover -s tests -v
!python -m seria.train --config configs/seria.yaml --phase pretrain --max-steps 20
```

7. Si le test mémoire passe, lance le préentraînement complet puis le SFT :

```bash
!python -m seria.train --config configs/seria.yaml --phase pretrain
!python -m seria.train --config configs/seria.yaml --phase sft --init-from /content/drive/MyDrive/Seria/checkpoints/seria-pretrain-final.pt
!python -m seria.evaluate --config configs/seria.yaml --split test
!python -m seria.generate --config configs/seria.yaml --checkpoint /content/drive/MyDrive/Seria/checkpoints/seria-sft-final.pt --prompt "Écris une fonction Python qui trie une liste."
```

Les checkpoints sont écrits dans `/content/drive/MyDrive/Seria/checkpoints` grâce à la configuration. Ne les laisse pas uniquement dans le disque temporaire Colab.

## Reprise et prudence

Le checkpoint conserve modèle, optimiseur, scheduler, scaler, étape et états RNG. La reprise restaure l'état d'entraînement ; l'ordre exact des batches peut toutefois différer après redémarrage.

Commence par `--max-steps 20`, observe la mémoire GPU et le débit, puis ajuste. Avec 4 096 tokens, microbatch 1 et activation checkpointing sont les réglages prudents. La T4 prend en charge FP16 ; BF16 n'est pas activé ici.

## Limites connues

- Le tokenizer doit être entraîné avant le modèle.
- Les données ne sont pas incluses dans Git.
- Le test set ne doit être consulté qu'à l'évaluation finale.
- Le nombre de mots n'est pas le nombre de tokens : le script d'audit donne une estimation après tokenisation.
