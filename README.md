# Seria v0.3 — modèle hybride français + programmation

Seria v0.3 est un modèle Transformer decoder-only entraîné from scratch. Cette branche vise un modèle expérimental d'environ **97,5 millions de paramètres**, orienté français général, programmation et documentation technique.

> **Important :** le corpus v0.2 (environ 4,16 millions de mots et 234 instructions) est trop petit pour entraîner correctement ce modèle. Il faut constituer un nouveau corpus nettement plus vaste et propre avant le véritable entraînement. Le code est un pipeline expérimental, pas une garantie de qualité conversationnelle.

## Architecture

| Paramètre | Valeur |
|---|---:|
| Paramètres entraînables | ~97 536 768 |
| Couches Transformer | 12 |
| Dimension cachée | 768 |
| Têtes d'attention | 12 |
| Dimension SwiGLU | 2048 |
| Vocabulaire BPE | 16 384 |
| Contexte | 2 048 tokens |
| Positionnement | RoPE |
| Normalisation | RMSNorm |
| Attention | PyTorch SDPA causale |
| Embeddings | liés |
| Précision GPU | FP16 |
| Gradient checkpointing | activé |

La configuration de départ est prudente pour une NVIDIA T4 de 16 Go : microbatch 1, accumulation 8, séquences 2048. Le débit et la mémoire doivent être mesurés avec un pilote court avant un entraînement long.

## Données attendues

Créer le dossier data/fr/seria-v0.3/ avec :

- pretraining-train.txt
- pretraining-validation.txt
- pretraining-test.txt
- instructions-train.jsonl
- instructions-validation.jsonl
- instructions-test.jsonl

Les fichiers de préentraînement sont des textes UTF-8. Les fichiers d'instructions sont au format JSONL, un objet JSON par ligne. Formats acceptés :

- {"prompt": "...", "completion": "..."}
- {"instruction": "...", "output": "..."}
- {"instruction": "...", "response": "..."}
- {"question": "...", "answer": "..."}
- {"messages": [{"role": "user", "content": "..."}, {"role": "assistant", "content": "..."}]}

### Répartition indicative

Point de départ à ajuster selon la qualité des données :

- 40 % français général ;
- 35 % programmation et documentation logicielle ;
- 15 % sciences et techniques ;
- 10 % explications et raisonnement.

Ne pas mélanger les ensembles train, validation et test. Dédupliquer les documents avant séparation, contrôler les licences, retirer les données personnelles et éviter les textes générés automatiquement de qualité inconnue. Le jeu de test doit rester hors de l'entraînement.

Pour un modèle de 100M, quelques millions de mots ne suffisent pas. Construire le corpus progressivement, viser d'abord un pilote de données de plusieurs dizaines de millions de tokens, puis augmenter vers plusieurs centaines de millions si les ressources le permettent. Le milliard de tokens est un objectif ultérieur, pas une condition pour lancer les tests techniques.

## Installation sur Google Colab

1. Créer un notebook Colab et sélectionner **GPU NVIDIA T4**.
2. Cloner cette branche :

~~~python
!git clone -b seria-v0.3 https://github.com/RonGarok/MindCode.git /content/MindCode
%cd /content/MindCode
!pip install -r requirements.txt
~~~

3. Monter Google Drive :

~~~python
from google.colab import drive
drive.mount("/content/drive")
~~~

4. Préparer les données dans Drive, puis les lier au dépôt. Exemple si le dossier Drive est MyDrive/Seria-v0.3/data :

~~~python
!mkdir -p data/fr
!ln -s /content/drive/MyDrive/Seria-v0.3/data data/fr/seria-v0.3
!mkdir -p /content/drive/MyDrive/Seria-v0.3/checkpoints
~~~

Si le lien existe déjà, ne pas exécuter une deuxième fois la commande ln -s.

5. Vérifier le GPU et les fichiers :

~~~python
import torch
print(torch.cuda.get_device_name(0) if torch.cuda.is_available() else "CUDA absent")
!find data/fr/seria-v0.3 -maxdepth 1 -type f -printf "%f %s bytes\n"
~~~

6. Entraîner le tokenizer **une seule fois**, uniquement avec le fichier train :

~~~python
!python -m seria.tokenizer train \
  --input data/fr/seria-v0.3/pretraining-train.txt \
  --output artifacts/tokenizer.json \
  --vocab-size 16384 \
  --min-frequency 2
~~~

Le tokenizer doit être conservé avec les checkpoints. Le pipeline vérifie son SHA256 et refuse une reprise ou une génération si le tokenizer ne correspond pas au checkpoint. Chaque checkpoint contient aussi le tokenizer en JSON, et le fichier tokenizer est copié dans le dossier de sauvegarde.

7. Exécuter les tests et un pilote très court :

~~~python
!python -m unittest discover -s tests -v
!python -m seria.train --config configs/seria-v0.3.yaml --phase pretrain --max-steps 10
~~~

Le pilote vérifie le fonctionnement du pipeline, pas la qualité du modèle. Contrôler la mémoire GPU, le débit, la loss et l'espace Drive. Si une erreur CUDA OOM survient, arrêter et réduire d'abord le contexte à 1024 dans la configuration, sans changer le vocabulaire après entraînement.

8. Lancer le préentraînement après validation du pilote :

~~~python
!python -m seria.train --config configs/seria-v0.3.yaml --phase pretrain
~~~

9. Lancer le SFT depuis le checkpoint de préentraînement :

~~~python
!python -m seria.train \
  --config configs/seria-v0.3.yaml \
  --phase sft \
  --init-from /content/drive/MyDrive/Seria-v0.3/checkpoints/seria-pretrain-final.pt
~~~

10. Évaluer et générer :

~~~python
!python -m seria.evaluate --config configs/seria-v0.3.yaml --task pretrain --split validation
!python -m seria.evaluate --config configs/seria-v0.3.yaml --task sft --split test
!python -m seria.generate \
  --config configs/seria-v0.3.yaml \
  --checkpoint /content/drive/MyDrive/Seria-v0.3/checkpoints/seria-sft-final.pt \
  --prompt "Explique la différence entre une liste et un tuple en Python." \
  --mode chat --max-new-tokens 160
~~~

## Reprise après une interruption Colab

Les checkpoints sont écrits dans Google Drive. Ils conservent les poids, l'optimiseur, le scheduler, le scaler, les états aléatoires, la configuration, les empreintes des données et le tokenizer complet.

Après reconnexion, recloner le dépôt, remonter Drive et recopier le tokenizer sauvegardé :

~~~python
!mkdir -p artifacts
!cp /content/drive/MyDrive/Seria-v0.3/checkpoints/tokenizer.json artifacts/tokenizer.json
~~~

Puis reprendre la même phase avec le checkpoint correspondant :

~~~python
!python -m seria.train \
  --config configs/seria-v0.3.yaml \
  --phase pretrain \
  --resume /content/drive/MyDrive/Seria-v0.3/checkpoints/seria-pretrain-step-5000.pt
~~~

Pour reprendre le SFT, utiliser --phase sft et un checkpoint SFT. Ne pas utiliser --init-from pour une reprise : --init-from initialise uniquement les poids, tandis que --resume restaure aussi l'état d'entraînement.

## Notes de capacité et limites

- Le modèle contient environ 97,5M paramètres, mais l'entraînement utilise aussi les gradients et les états de l'optimiseur. Le poids du modèle seul ne représente donc pas la mémoire GPU nécessaire.
- La T4 peut être limitée par le contexte, les activations ou les performances. Le pilote de 10 steps est obligatoire avant un long run.
- Les checkpoints complets contenant l'état AdamW peuvent être volumineux. Vérifier l'espace disponible dans Drive.
- Le cache de tokens est construit ligne par ligne et stocké dans le dossier configuré (par défaut /content/seria-cache sur Colab). Il est lié au hash du texte et du tokenizer et peut être reconstruit après une réinitialisation.
- Le pipeline n'inclut pas les corpus : ils doivent être collectés et placés localement/Drive.
- La loss de validation mesure la prédiction du prochain token ; elle ne suffit pas à démontrer une bonne capacité conversationnelle. Utiliser aussi les tests qualitatifs et de code.

## Structure

~~~text
seria/
  model.py
  tokenizer.py
  data.py
  train.py
  evaluate.py
  generate.py
configs/
  seria-v0.3.yaml
tests/
  test_model.py
  test_v03.py
~~~
