# Seria v0.2 — BPE research model

This is an isolated experimental training stack. It does not replace the stable v0.1 API or its byte-tokenizer checkpoint. v0.2 checkpoints use a different vocabulary and are not compatible with v0.1.

## Target configuration

- Decoder-only causal Transformer, pre-LayerNorm residual blocks, PyTorch SDPA causal attention.
- d_model=256, n_heads=4, n_layers=4, d_ff=768.
- Default context 512; BPE vocabulary target 4096; tied token embedding/output head.
- FP32 baseline, AdamW, gradient clipping 1.0, cosine learning-rate schedule.
- CPU defaults: two threads and batch size two. These are conservative starting values, not performance guarantees.

## Install

From the Seria directory, install requirements with pip.

## Data requirements

Prepare UTF-8 plain-text pretraining files from material you are legally allowed to use. Keep source, licence, retrieval date and transformation notes in a separate manifest. Do not scrape websites indiscriminately or train on restricted/private material. Split by source/document before training to prevent near-duplicate leakage. The training code deliberately does not download or fabricate a corpus.

Instruction tuning accepts JSONL, one object per line, in either format:

    {"messages":[{"role":"user","content":"Que fait len() en Python ?"},{"role":"assistant","content":"len() renvoie le nombre d'éléments."}]}
    {"prompt":"Question : que fait len() ?","completion":"len() renvoie le nombre d'éléments."}

Every messages record must end with an assistant message. Prompt tokens are masked from instruction loss. Provide separate training and validation files for both pretraining and instruction tuning; the CLI requires --validation-input and never randomly splits adjacent tokens from one document. Keep a third fixed held-out test set out of training and model selection.

## Pipeline

1. Train and freeze BPE on training text only.
2. Run causal language-model pretraining on a substantial licensed text corpus.
3. Run instruction tuning from the pretraining checkpoint with a separate instruction corpus.
4. Evaluate on a fixed held-out set and manually inspect generations. Loss alone is not a quality certificate.

Example commands from Seria/:

    python -m seria.v02.train tokenizer --input data/pretraining.txt --output tokenizers/seria-bpe-4096.json --vocab-size 4096
    python -m seria.v02.train pretrain --input data/pretraining.txt --validation-input data/pretraining-validation.txt --tokenizer tokenizers/seria-bpe-4096.json --steps 1000 --batch-size 2 --seq-len 512 --cpu-threads 2 --output checkpoints/seria-v02-pretrain.pt
    python -m seria.v02.train finetune --input data/instructions-train.jsonl --validation-input data/instructions-validation.jsonl --tokenizer tokenizers/seria-bpe-4096.json --init checkpoints/seria-v02-pretrain.pt --steps 500 --batch-size 2 --seq-len 512 --cpu-threads 2 --output checkpoints/seria-v02.pt

The corpus must yield many independent 512-token windows. Example step counts are smoke-test starting points, not a recommended full training schedule. On a 4-vCPU/4-GB VPS, training can be slow; monitor RAM, disk and validation loss. Save checkpoints outside version control unless explicitly intended.

## Checkpoints and serving

A checkpoint stores format_version=2, model config, state dict, stage metadata and tokenizer path. Keep the exact tokenizer JSON beside each checkpoint and verify vocabulary/special-token IDs before loading. The existing v0.1 server remains unchanged and cannot load v0.2 checkpoints. A separate v0.2 inference/API integration remains a migration task; do not point the v0.1 service at a v0.2 checkpoint.

## Limitations

This is a compact research baseline, not a competitive foundation model. BPE reduces sequence length but does not create knowledge or reasoning ability. Web research remains an external retrieval system; sources must be checked and citations must be traceable. This stack does not yet implement semantic source verification, retrieval evaluation, KV cache, distributed training, or automatic dataset licensing checks.

## Runtime and research-assisted API

The v0.2 runner and API are separate from the legacy byte-tokenizer server:

    SERIA_API_KEY='replace-with-a-long-random-secret' \
    SERIA_V02_CHECKPOINT=checkpoints/seria-v02.pt \
    SERIA_V02_TOKENIZER=tokenizers/seria-bpe-4096.json \
    python -m seria.v02.server

The service binds to 127.0.0.1:6474 by default and exposes GET /health and authenticated POST /v1/chat/completions. Put it behind a TLS reverse proxy before remote access. The research adapter reuses the existing SQLite KnowledgeStore and KnowledgeEngine. Retrieved pages are untrusted context; returned source URLs are provenance, not proof of truth. Network search may be slow or unavailable and is controlled by SERIA_WEB_SEARCH.

Example request body:

    {"messages":[{"role":"user","content":"Explique les espaces de noms Linux."}],"web_search":true,"max_tokens":160}

The API requires Authorization: Bearer YOUR_KEY. Do not expose the service publicly without TLS, rate limiting, firewall rules and a secret key.
