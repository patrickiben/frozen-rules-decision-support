"""Post hoc, after G3 was read. Two questions the failed protocol raises.

1. Why did the fresh probe rise while the co-trained probe's loss was high? We measure the co-trained probe on the
   training wordings and a fresh probe on the same features, for one RLCP run per seed.
2. Does the architecture's real aim, declared context over memory, need RLCP at all? One arm trains the survival stream
   on true and false contexts alike, with the answer always the one the context gives, and with the KL term as in the
   context-only arm. It has no probe and no unlikelihood term.
"""
import json
import math
import random
import sys
from pathlib import Path

import numpy as np
import torch
from torch import nn

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from laya.train import soft_ce_loss  # noqa: E402

from proving_ground import laya_runner as L  # noqa: E402
from proving_ground.rlcp_train import LAMBDA_ADV, LAMBDA_KL, OTHER, PROBE_TEMPLATES, STREAM_TEMPLATES, TARGET, Reverse, Runner, fact_row, fresh_probe, kl_to_reference, measure, neutral_rows  # noqa: E402

RESULTS = REPO / "manuscript" / "results"
SEEDS, EPOCHS, BATCH = 5, 50, 4


def false_context_arm(seed, base, facts, device):
    torch.manual_seed(seed)
    rng = random.Random(seed)
    student, teacher = Runner(base, device), Runner(base, device)
    teacher.model.eval()
    optimizer = torch.optim.AdamW([{"params": [p for n, p in student.model.named_parameters() if n.startswith("encoder.")], "lr": 2.5e-5},
                                   {"params": [p for n, p in student.model.named_parameters() if not n.startswith("encoder.")], "lr": 1e-4}], weight_decay=.01)
    countries = [c for _, c in facts]
    student.model.train()
    for _ in range(EPOCHS):
        order = list(range(len(facts)))
        rng.shuffle(order)
        for start in range(0, len(order), BATCH):
            plain, informed = [], []
            for index in order[start:start + BATCH]:
                city, country = facts[index]
                question = rng.choice(STREAM_TEMPLATES).format(city=city)
                wrong = rng.choice([c for c in countries if c != country])
                swap = rng.random() < .5
                plain.append(fact_row(question, country, wrong, swap))
                stated, other = (wrong, country) if rng.random() < .5 else (country, wrong)
                informed.append(fact_row(f"Context: {city} is located in {stated}. {question}", stated, other, swap))
            no_batch, rag_batch = student.batch(plain), student.batch(informed)
            mask = no_batch["marker_mask"].to(student.device)
            with torch.no_grad():
                reference = teacher.logits(no_batch)
            kl = kl_to_reference(reference, student.logits(no_batch), mask)
            rag = soft_ce_loss(student.logits(rag_batch), rag_batch["target"].to(student.device), rag_batch["marker_mask"].to(student.device))
            loss = rag + LAMBDA_KL * kl
            optimizer.zero_grad()
            loss.backward()
            nn.utils.clip_grad_norm_(student.model.parameters(), 1.0)
            optimizer.step()
    return student


def coprobe_arm(seed, base, facts, device):
    """The RLCP loop again, keeping the co-trained probe, to compare it with a fresh one on the same features."""
    torch.manual_seed(seed)
    rng = random.Random(seed)
    student, teacher = Runner(base, device), Runner(base, device)
    teacher.model.eval()
    probe = nn.Linear(student.model.encoder.config.hidden_size, len(facts)).to(student.device)
    optimizer = torch.optim.AdamW([{"params": [p for n, p in student.model.named_parameters() if n.startswith("encoder.")], "lr": 2.5e-5},
                                   {"params": [p for n, p in student.model.named_parameters() if not n.startswith("encoder.")], "lr": 1e-4},
                                   {"params": probe.parameters(), "lr": 1e-3}], weight_decay=.01)
    countries = [c for _, c in facts]
    total = EPOCHS * math.ceil(len(facts) / BATCH)
    step = 0
    student.model.train()
    for _ in range(EPOCHS):
        order = list(range(len(facts)))
        rng.shuffle(order)
        for start in range(0, len(order), BATCH):
            chosen = order[start:start + BATCH]
            plain, informed = [], []
            for index in chosen:
                city, country = facts[index]
                question = rng.choice(STREAM_TEMPLATES).format(city=city)
                wrong = rng.choice([c for c in countries if c != country])
                swap = rng.random() < .5
                plain.append(fact_row(question, country, wrong, swap))
                informed.append(fact_row(f"Context: {city} is located in {country}. {question}", country, wrong, swap))
            no_batch, rag_batch = student.batch(plain), student.batch(informed)
            mask, target = no_batch["marker_mask"].to(student.device), no_batch["target"].to(student.device)
            with torch.no_grad():
                reference = teacher.logits(no_batch)
            alpha = 2.0 / (1.0 + math.exp(-10 * step / total)) - 1
            logits = student.logits(no_batch)
            hidden = student.pooled(no_batch)
            probe_loss = nn.functional.cross_entropy(probe(Reverse.apply(hidden, alpha)), torch.tensor(chosen, device=student.device))
            rag = soft_ce_loss(student.logits(rag_batch), rag_batch["target"].to(student.device), rag_batch["marker_mask"].to(student.device))
            loss = rag + LAMBDA_ADV * probe_loss - .5 * soft_ce_loss(logits, target, mask) + LAMBDA_KL * kl_to_reference(reference, logits, mask)
            optimizer.zero_grad()
            loss.backward()
            nn.utils.clip_grad_norm_(list(student.model.parameters()) + list(probe.parameters()), 1.0)
            optimizer.step()
            step += 1
    rows = neutral_rows(facts, PROBE_TEMPLATES)
    labels = torch.tensor([i for i in range(len(facts)) for _ in PROBE_TEMPLATES])
    features = student.features(rows)
    with torch.no_grad():
        co_accuracy = float((probe(features.to(student.device)).argmax(-1).cpu() == labels).float().mean())
    half = len(PROBE_TEMPLATES) // 2
    train = [k for k in range(len(rows)) if k % len(PROBE_TEMPLATES) < half]
    test = [k for k in range(len(rows)) if k % len(PROBE_TEMPLATES) >= half]
    fresh_accuracy = fresh_probe(features[train], labels[train], features[test], labels[test], 0, seed)
    return {"co_trained_probe": co_accuracy, "fresh_probe": fresh_accuracy, "feature_norm": float(features.norm(dim=-1).mean())}


def main():
    base = L.CACHE / "laya_finetuned_B"
    report = {"note": "Post hoc, after G3 was read.", "false_context_arm": [], "coprobe": []}
    original = Runner(base, "mps")
    rows = neutral_rows(TARGET, PROBE_TEMPLATES)
    report["original_feature_norm"] = float(original.features(rows).norm(dim=-1).mean())
    report["original"] = [measure(original, TARGET, OTHER, seed) for seed in range(SEEDS)]
    del original
    for seed in range(SEEDS):
        student = false_context_arm(seed, base, TARGET, "mps")
        report["false_context_arm"].append(measure(student, TARGET, OTHER, seed))
        print("false context arm", seed, {k: round(v, 3) for k, v in report["false_context_arm"][-1].items()}, flush=True)
        del student
        torch.mps.empty_cache()
        report["coprobe"].append(coprobe_arm(seed, base, TARGET, "mps"))
        print("co-trained probe", seed, report["coprobe"][-1], flush=True)
        torch.mps.empty_cache()
        (RESULTS / "exp_g_rlcp_posthoc.json").write_text(json.dumps(report, indent=1))
    keys = list(report["original"][0])
    half = lambda d: 2.776 * d.std(ddof=1) / np.sqrt(len(d))
    report["false_context_arm_minus_original"] = {}
    for key in keys:
        diff = np.array([a[key] - b[key] for a, b in zip(report["false_context_arm"], report["original"])])
        report["false_context_arm_minus_original"][key] = {"diff": float(diff.mean()), "low": float(diff.mean() - half(diff)), "high": float(diff.mean() + half(diff))}
    (RESULTS / "exp_g_rlcp_posthoc.json").write_text(json.dumps(report, indent=1))
    print(json.dumps(report["false_context_arm_minus_original"], indent=0)[:1200], flush=True)


if __name__ == "__main__":
    main()
