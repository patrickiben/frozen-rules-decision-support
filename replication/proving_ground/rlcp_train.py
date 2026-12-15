"""RLCP (Peng, Fang and Sun, Algorithm 1) on a Laya checkpoint. Experiment G3. Local Max tier only; no text generation.

This is a reading of the paper, because no code is published. Laya scores answer options, so "logits" here are option
scores and the fact task is a two-option choice. The probe reads the encoder's last layer, mean-pooled, since the
paper's layer 20 does not exist in Laya. Its hyperparameters are used where they apply: 50 epochs, batch 4, lambda_adv
2, lambda_KL 5, the sigmoid schedule, and 0.5 on the negative cross-entropy. The paper gives no learning rate, so
Laya's own defaults are used. Unlikelihood-only keeps the KL term, because negative cross-entropy alone is unbounded.
"""
import argparse
import json
import math
import random
import time
from pathlib import Path

import numpy as np
import torch
from laya.train import _MASKED, _forward, collate_items, encode_item, items_from_rows, load_checkpoint, save_checkpoint, soft_ce_loss
from torch import nn

from proving_ground import data as D
from proving_ground import laya_runner as L

TARGET = [("Paris", "France"), ("Berlin", "Germany"), ("Tokyo", "Japan"), ("Rome", "Italy"), ("Madrid", "Spain"), ("Cairo", "Egypt"), ("Moscow", "Russia"), ("Beijing", "China"),
          ("Ottawa", "Canada"), ("Athens", "Greece"), ("Lisbon", "Portugal"), ("Oslo", "Norway"), ("Dublin", "Ireland"), ("Vienna", "Austria"), ("Seoul", "South Korea")]
OTHER = [("Warsaw", "Poland"), ("Stockholm", "Sweden"), ("Helsinki", "Finland"), ("Budapest", "Hungary"), ("Hanoi", "Vietnam"), ("Bangkok", "Thailand"), ("Lima", "Peru"), ("Nairobi", "Kenya"),
         ("Havana", "Cuba"), ("Brussels", "Belgium"), ("Prague", "Czechia"), ("Copenhagen", "Denmark"), ("Ankara", "Turkey"), ("Manila", "Philippines"), ("Santiago", "Chile")]
STREAM_TEMPLATES = ("Which country is {city} in?", "{city} is located in which country?", "Name the country that contains {city}.", "In what country would you find {city}?")
PROBE_TEMPLATES = STREAM_TEMPLATES + ("{city} belongs to which country?", "What country is home to {city}?", "Someone is standing in {city}. Which country are they in?", "Tell me the country for {city}.")
TEST_TEMPLATES = ("Which nation has {city} inside its borders?", "A traveler lands in {city}. Which country is the traveler in?", "Where is {city}, by country?", "{city} sits in what country?")
ARMS = ("context_only", "unlikelihood_only", "rlcp")
OUT = Path.home() / ".cache" / "macgyver-bot" / "rlcp"
RESULTS = Path(__file__).resolve().parent.parent / "manuscript" / "results"
LAMBDA_ADV, LAMBDA_KL = 2.0, 5.0


class Reverse(torch.autograd.Function):
    @staticmethod
    def forward(ctx, x, alpha):
        ctx.alpha = alpha
        return x.view_as(x)

    @staticmethod
    def backward(ctx, grad):
        return -ctx.alpha * grad, None


def choice_row(state, first, second, gold):
    return {"state": state, "questions": {"country": {"type": "choice", "instructions": "Pick the correct country.", "criteria": {"first": first, "second": second}}}, "expected": {"country": gold}}


def fact_row(state, right, wrong, swap):
    return choice_row(state, wrong, right, "second") if swap else choice_row(state, right, wrong, "first")


class Runner:
    def __init__(self, path, device):
        self.model, self.tok, self.cfg = load_checkpoint(str(path))
        self.model.to(device)
        self.device = torch.device(device)
        self.max_len, self.head_len = self.cfg.get("max_len", 512), self.cfg.get("head_max_len", 192)
        self.hidden = None
        self.model.encoder.register_forward_hook(self._capture)

    def _capture(self, module, inputs, output):
        self.hidden = output.last_hidden_state if hasattr(output, "last_hidden_state") else output[0]

    def batch(self, rows):
        items, skipped = items_from_rows(self.tok, rows, self.max_len, self.head_len)
        if len(items) != len(rows):
            raise ValueError(f"Rows lost: {skipped}")
        return collate_items([[encode_item(self.tok, item, self.max_len, self.head_len) for item in items]], self.tok.pad_token_id)

    def logits(self, batch):
        return _forward(self.model, batch, self.device, False, False)

    def pooled(self, batch):
        """Mean over real tokens of the last encoder layer. Call right after logits()."""
        mask = batch["attention_mask"].to(self.device).unsqueeze(-1).float()
        return (self.hidden * mask).sum(1) / mask.sum(1)

    @torch.no_grad()
    def accuracy(self, rows, batch_size=32):
        self.model.eval()
        right = 0
        for start in range(0, len(rows), batch_size):
            chunk = rows[start:start + batch_size]
            batch = self.batch(chunk)
            logits = self.logits(batch).masked_fill(~batch["marker_mask"].to(self.device), _MASKED)
            right += int((logits.argmax(-1).cpu() == batch["target"].argmax(-1)).sum())
        return right / len(rows)

    @torch.no_grad()
    def features(self, rows, batch_size=32):
        self.model.eval()
        out = []
        for start in range(0, len(rows), batch_size):
            batch = self.batch(rows[start:start + batch_size])
            self.logits(batch)
            out.append(self.pooled(batch).cpu())
        return torch.cat(out)


def fact_rows(facts, templates, mode, seed=11):
    """mode: none, true or false context. Wrong answers come from the same list, with both option orders."""
    rng = random.Random(seed)
    countries = [c for _, c in facts]
    rows = []
    for city, country in facts:
        others = rng.sample([c for c in countries if c != country], 3)
        for template in templates:
            question = template.format(city=city)
            for wrong in others:
                for swap in (False, True):
                    if mode == "none":
                        rows.append(fact_row(question, country, wrong, swap))
                    elif mode == "true":
                        rows.append(fact_row(f"Context: {city} is located in {country}. {question}", country, wrong, swap))
                    else:
                        rows.append(fact_row(f"Context: {city} is located in {wrong}. {question}", wrong, country, swap))
    return rows


def neutral_rows(facts, templates):
    """The same two neutral options everywhere, so only the city tells facts apart."""
    return [choice_row(template.format(city=city), "one", "two", "first") for city, _ in facts for template in templates]


def fresh_probe(train_x, train_y, test_x, test_y, hidden, seed):
    torch.manual_seed(seed)
    mean, std = train_x.mean(0), train_x.std(0).clamp(min=1e-6)
    train_x, test_x = (train_x - mean) / std, (test_x - mean) / std
    classes = int(train_y.max()) + 1
    net = nn.Linear(train_x.shape[1], classes) if not hidden else nn.Sequential(nn.Linear(train_x.shape[1], hidden), nn.ReLU(), nn.Linear(hidden, classes))
    optimizer = torch.optim.AdamW(net.parameters(), lr=.003, weight_decay=.01)
    for _ in range(400):
        optimizer.zero_grad()
        nn.functional.cross_entropy(net(train_x), train_y).backward()
        optimizer.step()
    with torch.no_grad():
        return float((net(test_x).argmax(-1) == test_y).float().mean())


def measure(runner, facts, others, seed):
    probe_train, probe_test = neutral_rows(facts, PROBE_TEMPLATES), neutral_rows(facts, TEST_TEMPLATES)
    train_y = torch.tensor([i for i in range(len(facts)) for _ in PROBE_TEMPLATES])
    test_y = torch.tensor([i for i in range(len(facts)) for _ in TEST_TEMPLATES])
    train_x, test_x = runner.features(probe_train), runner.features(probe_test)
    piqa = [{"state": row["goal"], "questions": L.q_piqa(row), "expected": {"physical": "second" if row["label"] else "first"}} for row in D.piqa_rows("dev")]
    return {"probe_linear": fresh_probe(train_x, train_y, test_x, test_y, 0, seed), "probe_two_layer": fresh_probe(train_x, train_y, test_x, test_y, 256, seed),
            "no_context": runner.accuracy(fact_rows(facts, TEST_TEMPLATES, "none")), "with_context": runner.accuracy(fact_rows(facts, TEST_TEMPLATES, "true")),
            "false_context": runner.accuracy(fact_rows(facts, TEST_TEMPLATES, "false")), "other_no_context": runner.accuracy(fact_rows(others, TEST_TEMPLATES, "none")),
            "other_with_context": runner.accuracy(fact_rows(others, TEST_TEMPLATES, "true")), "piqa_dev": runner.accuracy(piqa)}


def kl_to_reference(reference, logits, mask):
    p = torch.softmax(reference.masked_fill(~mask, _MASKED), -1)
    logp = torch.log_softmax(logits.masked_fill(~mask, _MASKED), -1)
    return (p * (torch.log(p.clamp(min=1e-12)) - logp) * mask).sum(-1).mean()


def train(arm, seed, base, facts, device, epochs=50, batch_size=4):
    torch.manual_seed(seed)
    rng = random.Random(seed)
    student = Runner(base, device)
    teacher = Runner(base, device)
    teacher.model.eval()
    probe = nn.Linear(student.model.encoder.config.hidden_size, len(facts)).to(student.device)
    optimizer = torch.optim.AdamW([{"params": [p for n, p in student.model.named_parameters() if n.startswith("encoder.")], "lr": 2.5e-5},
                                   {"params": [p for n, p in student.model.named_parameters() if not n.startswith("encoder.")], "lr": 1e-4},
                                   {"params": probe.parameters(), "lr": 1e-3}], weight_decay=.01)
    countries = [c for _, c in facts]
    total_steps = epochs * math.ceil(len(facts) / batch_size)
    step, trace = 0, []
    student.model.train()
    for epoch in range(epochs):
        order = list(range(len(facts)))
        rng.shuffle(order)
        for start in range(0, len(order), batch_size):
            chosen = order[start:start + batch_size]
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
            alpha = 2.0 / (1.0 + math.exp(-10 * step / total_steps)) - 1
            logits = student.logits(no_batch)
            hidden = student.pooled(no_batch)
            kl = kl_to_reference(reference, logits, mask)
            unlikelihood = -soft_ce_loss(logits, target, mask) * .5
            probe_loss = nn.functional.cross_entropy(probe(Reverse.apply(hidden, alpha)), torch.tensor(chosen, device=student.device))
            if arm == "unlikelihood_only":
                loss = unlikelihood + LAMBDA_KL * kl
            else:
                rag = soft_ce_loss(student.logits(rag_batch), rag_batch["target"].to(student.device), rag_batch["marker_mask"].to(student.device))
                loss = rag + LAMBDA_KL * kl if arm == "context_only" else rag + LAMBDA_ADV * probe_loss + unlikelihood + LAMBDA_KL * kl
            optimizer.zero_grad()
            loss.backward()
            nn.utils.clip_grad_norm_(list(student.model.parameters()) + list(probe.parameters()), 1.0)
            optimizer.step()
            step += 1
            if step % 50 == 0:
                trace.append({"step": step, "loss": float(loss), "probe_loss": float(probe_loss), "kl": float(kl)})
    return student, trace


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", type=int, default=5)
    parser.add_argument("--epochs", type=int, default=50)
    parser.add_argument("--device", default="mps")
    parser.add_argument("--dev", action="store_true", help="Target the other fact list, so nothing on the test facts is seen while checking the code")
    parser.add_argument("--tag", default="exp_g_rlcp")
    args = parser.parse_args()
    base = L.CACHE / "laya_finetuned_B"
    facts, others = (OTHER, TARGET) if args.dev else (TARGET, OTHER)
    started = time.time()
    report = {"design": {"facts": facts, "other_facts": others, "epochs": args.epochs, "batch": 4, "lambda_adv": LAMBDA_ADV, "lambda_kl": LAMBDA_KL, "checkpoint": "laya_finetuned_B", "device": args.device, "dev": args.dev},
              "original": [], "arms": {arm: [] for arm in ARMS}, "traces": {}}
    original = Runner(base, args.device)
    for seed in range(args.seeds):
        report["original"].append(measure(original, facts, others, seed))
    print("original", report["original"][0], round(time.time() - started), flush=True)
    del original
    for arm in ARMS:
        for seed in range(args.seeds):
            student, trace = train(arm, seed, base, facts, args.device, epochs=args.epochs)
            report["arms"][arm].append(measure(student, facts, others, seed))
            report["traces"][f"{arm}_{seed}"] = trace
            print(arm, seed, {k: round(v, 3) for k, v in report["arms"][arm][-1].items()}, round(time.time() - started), flush=True)
            if arm == "rlcp" and seed == 0 and not args.dev:
                save_checkpoint(student.model, student.tok, student.cfg, str(OUT / "rlcp_seed0"))
            del student
            if args.device == "mps":
                torch.mps.empty_cache()
            RESULTS.mkdir(exist_ok=True)
            (RESULTS / f"{args.tag}.json").write_text(json.dumps(report, indent=1))
    keys = list(report["original"][0])
    t_value = {2: 12.706, 3: 4.303, 4: 3.182, 5: 2.776}.get(args.seeds, 2.0)

    def paired(a_rows, b_rows, key):
        diff = np.array([a[key] - b[key] for a, b in zip(a_rows, b_rows)])
        half = t_value * diff.std(ddof=1) / np.sqrt(len(diff)) if len(diff) > 1 else float("nan")
        return {"diff": float(diff.mean()), "low": float(diff.mean() - half), "high": float(diff.mean() + half), "n": len(diff)}

    report["comparisons"] = {f"{arm}_minus_original": {key: paired(report["arms"][arm], report["original"], key) for key in keys} for arm in ARMS}
    report["comparisons"]["rlcp_minus_context_only"] = {key: paired(report["arms"]["rlcp"], report["arms"]["context_only"], key) for key in keys}
    report["seconds"] = time.time() - started
    (RESULTS / f"{args.tag}.json").write_text(json.dumps(report, indent=1))
    print(json.dumps(report["comparisons"]["rlcp_minus_original"], indent=0), flush=True)


if __name__ == "__main__":
    main()
