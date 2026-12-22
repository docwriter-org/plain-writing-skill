#!/usr/bin/env python3
"""Compare the plain-writing skill with no skill and with the previous skill.

Each task is written three times by the same model: with no skill (baseline),
with the previous skill, and with the current skill. A judge then compares the
current text with each of the other two on every rule in the current SKILL.md.

Usage:
  cd evals
  uv sync
  uv run python run_eval.py --ids 05,12,32,50,59 --out outputs/pilot
  uv run python run_eval.py --out outputs/all

Finished tasks in --out are reused when the skills, models, and effort match,
so a stopped run can be started again without paying twice.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Literal

import anthropic
from dotenv import load_dotenv
from pydantic import BaseModel, ValidationError

ROOT = Path(__file__).resolve().parents[1]
EVALS = Path(__file__).resolve().parent
SOURCES = EVALS / "sources"
DATASET = EVALS / "dataset.jsonl"
SKILL = ROOT / "skills" / "plain-writing" / "SKILL.md"
PREVIOUS_SKILL = EVALS / "skills" / "previous.md"
DEFAULT_OUT = EVALS / "outputs" / "all"

DEFAULT_MODEL = "claude-opus-5-6"
DEFAULT_JUDGE_MODEL = "claude-opus-5-6"
DEFAULT_EFFORT = "medium"
DEFAULT_CONCURRENCY = 8
MAX_TOKENS = 16000  # Includes thinking tokens.

# Dollars per million input and output tokens, for the cost estimate.
PRICES = {
    "claude-opus-5-6": (4.0, 20.0),
    "claude-sonnet-5-6": (2.0, 10.0),
}

BASELINE_SYSTEM = (
    "You are a helpful writing assistant. Write a clear, complete response. "
    "Return only the requested writing."
)

JUDGE_SYSTEM = """You compare two texts against one writing rule.

Judge only this rule. Ignore every other writing preference. If both texts follow
the rule about equally, return "tie". If one text drops important task content so
badly that the comparison is unfair, still judge only the writing rule, and prefer
the text that follows the rule unless both break it equally.

In the rule, "you" is the writer and "I", "me", and "my" are the user who gave
the task. Give one short sentence as the reason, then the winner."""

# Reported apart from the rules. "Be as concise as possible" can reward a text
# for leaving out facts, and no writing rule would catch the loss.
FACTS_CHECK = {
    "id": 0,
    "title": "Keeps the facts (not a skill rule)",
    "text": (
        "The text keeps every fact, number, and caveat that the task asks for or "
        "that the reader needs, and it adds no unsupported claims."
    ),
    "needs_history": False,
}


class Verdict(BaseModel):
    reason: str
    winner: Literal["a", "b", "tie"]


class Usage:
    """Adds up tokens across threads, by model."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.by_model: dict[str, dict[str, int]] = {}

    def add(self, model: str, usage) -> None:
        with self.lock:
            row = self.by_model.setdefault(model, {"calls": 0, "input": 0, "output": 0})
            row["calls"] += 1
            row["input"] += usage.input_tokens
            row["output"] += usage.output_tokens

    def cost(self) -> float | None:
        if any(model not in PRICES for model in self.by_model):
            return None
        return sum(
            (row["input"] * PRICES[model][0] + row["output"] * PRICES[model][1]) / 1e6
            for model, row in self.by_model.items()
        )


def parse_criteria(skill_text: str) -> list[dict]:
    """Read one rule from each top-level bullet in the skill body."""
    body = re.sub(r"\A---\n.*?\n---\n", "", skill_text, flags=re.DOTALL)
    rules = [
        re.sub(r"\s+", " ", match).strip()
        for match in re.findall(r"^- (.+(?:\n  .+)*)", body, re.MULTILINE)
    ]
    if not rules:
        raise RuntimeError("No rules found. Each rule must be a top-level '- ' bullet.")
    return [
        {
            "id": number,
            "title": re.split(r"(?<=[.!?])\s", rule, maxsplit=1)[0],
            "text": rule,
            "needs_history": "original words" in rule,
        }
        for number, rule in enumerate(rules, start=1)
    ]


def load_dataset(
    path: Path,
    limit: int | None = None,
    category: str | None = None,
    ids: set[str] | None = None,
) -> list[dict]:
    items = []
    with path.open() as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            item = json.loads(line)
            if category and item.get("category") != category:
                continue
            if ids and item.get("id") not in ids:
                continue
            items.append(item)
            if limit is not None and len(items) >= limit:
                break
    return items


def load_history_messages(item: dict) -> list[dict]:
    history_file = item.get("history_file")
    if not history_file:
        return []
    path = SOURCES / history_file
    payload = json.loads(path.read_text())
    messages = payload.get("messages") or []
    cleaned = []
    for message in messages:
        role = message.get("role")
        content = message.get("content", "")
        if role not in ("user", "assistant"):
            continue
        if not isinstance(content, str) or not content.strip():
            continue
        cleaned.append({"role": role, "content": content})
    return cleaned


def build_messages(item: dict) -> list[dict]:
    history = load_history_messages(item)
    prompt = item["prompt"]
    if not history:
        return [{"role": "user", "content": prompt}]
    messages = list(history)
    if messages and messages[-1]["role"] == "user":
        messages[-1]["content"] += "\n\n" + prompt
    else:
        messages.append({"role": "user", "content": prompt})
    return messages


def call(client, usage: Usage, slots, model: str, effort: str, system: str,
         messages: list[dict], schema=None):
    """Make one API call. Raise unless the model finished normally."""
    # No refusal fallback on purpose: a different model answering would corrupt
    # the comparison, so a refusal is reported as an error instead.
    kwargs = {
        "model": model,
        "max_tokens": MAX_TOKENS,
        "system": system,
        "messages": messages,
        "output_config": {"effort": effort},
    }
    with slots:
        if schema is None:
            response = client.messages.create(**kwargs)
        else:
            response = client.messages.parse(**kwargs, output_format=schema)
    usage.add(model, response.usage)
    if response.stop_reason != "end_turn":
        raise RuntimeError(f"{model} stopped with {response.stop_reason}")
    if schema is not None:
        if response.parsed_output is None:
            raise RuntimeError(f"{model} returned no verdict")
        return response.parsed_output
    text = "".join(b.text for b in response.content if b.type == "text").strip()
    if not text:
        raise RuntimeError(f"{model} returned no text")
    return text


def judge_criterion(ask, criterion: dict, item: dict, opponent: str,
                    skill_text: str, other_text: str, user_messages: str) -> dict:
    # Hide which text is which. The seed makes the order repeatable.
    seed = f"{item['id']}:{opponent}:{criterion['id']}"
    skill_is_a = random.Random(seed).random() < 0.5
    text_a, text_b = (skill_text, other_text) if skill_is_a else (other_text, skill_text)
    earlier = ""
    if criterion["needs_history"] and user_messages:
        earlier = f"<earlier_user_messages>\n{user_messages}\n</earlier_user_messages>\n\n"
    prompt = (
        f"{earlier}<task_prompt>\n{item['prompt']}\n</task_prompt>\n\n"
        f"<text_a>\n{text_a}\n</text_a>\n\n<text_b>\n{text_b}\n</text_b>\n\n"
        f"<writing_rule>\n{criterion['text']}\n</writing_rule>"
    )
    row = {"id": criterion["id"], "title": criterion["title"],
           "a_is": "skill" if skill_is_a else opponent}
    for attempt in range(2):
        try:
            verdict = ask(prompt)
            break
        except (RuntimeError, ValidationError) as exc:
            if attempt == 1:
                return {**row, "winner": None, "skill_better": None,
                        "error": str(exc), "reason": f"Judge error: {exc}"}
    better = None if verdict.winner == "tie" else (verdict.winner == "a") == skill_is_a
    return {**row, "winner": verdict.winner, "skill_better": better,
            "reason": verdict.reason.strip()}


def tally(rows: list[dict]) -> dict:
    facts = next((r for r in rows if r["id"] == FACTS_CHECK["id"]), None)
    rules = [r for r in rows if r["id"] != FACTS_CHECK["id"]]
    wins = sum(r["skill_better"] is True for r in rules)
    losses = sum(r["skill_better"] is False for r in rules)
    errors = sum("error" in r for r in rows)
    return {
        "skill_better": None if wins == losses else wins > losses,
        "skill_criteria_wins": wins,
        "baseline_criteria_wins": losses,
        "criteria_ties": len(rules) - wins - losses - sum("error" in r for r in rules),
        "judge_errors": errors,
        "facts": facts,
        "criteria": rules,
    }


def run_one_item(item: dict, ctx: dict) -> dict:
    path = ctx["out"] / f"{item['id']}.json"
    if path.exists():
        saved = json.loads(path.read_text())
        if saved.get("run_key") == ctx["run_key"] and saved.get("complete"):
            print(f"reuse {item['id']}", flush=True)
            return saved

    messages = build_messages(item)
    # The history stops before the task prompt, which the judge sees on its own.
    user_messages = "\n\n".join(
        m["content"] for m in load_history_messages(item) if m["role"] == "user"
    )
    with ThreadPoolExecutor(max_workers=3) as pool:
        writing = {name: pool.submit(ctx["write"], system, messages)
                   for name, system in ctx["systems"].items()}
        texts = {name: future.result() for name, future in writing.items()}

    checks = [*ctx["criteria"], FACTS_CHECK]
    with ThreadPoolExecutor(max_workers=2 * len(checks)) as pool:
        judging = {
            name: [pool.submit(judge_criterion, ctx["judge"], check, item, name,
                               texts["skill"], texts[name], user_messages)
                   for check in checks]
            for name in ("baseline", "previous")
        }
        verdicts = {name: tally([f.result() for f in futures])
                    for name, futures in judging.items()}

    row = {
        "id": item["id"],
        "category": item.get("category", ""),
        "prompt": item["prompt"],
        "history_file": item.get("history_file"),
        "model": ctx["model"],
        "judge_model": ctx["judge_model"],
        "run_key": ctx["run_key"],
        "complete": not any(v["judge_errors"] for v in verdicts.values()),
        "baseline": texts["baseline"],
        "previous": texts["previous"],
        "with_skill": texts["skill"],
        "words": {name: len(text.split()) for name, text in texts.items()},
        "judgment": verdicts["baseline"],
        "judgment_vs_previous": verdicts["previous"],
    }
    path.write_text(json.dumps(row, indent=2) + "\n")
    print(f"done {item['id']} " + " ".join(
        f"vs_{name}={v['skill_criteria_wins']}-{v['baseline_criteria_wins']}-"
        f"{v['criteria_ties']}" for name, v in verdicts.items()), flush=True)
    return row


def summarize(rows: list[dict], key: str) -> dict:
    judged = [r[key] for r in rows if key in r]
    by_rule: dict[int, dict] = {}
    facts = {"skill_wins": 0, "other_wins": 0, "ties": 0}

    def count(bucket: dict, verdict: dict) -> None:
        if "error" in verdict:
            return
        name = {True: "skill_wins", False: "other_wins", None: "ties"}
        bucket[name[verdict["skill_better"]]] += 1

    for judgment in judged:
        for verdict in judgment["criteria"]:
            count(by_rule.setdefault(verdict["id"], {
                "title": verdict["title"], "skill_wins": 0, "other_wins": 0, "ties": 0,
            }), verdict)
        count(facts, judgment["facts"])
    return {
        "tasks_won": sum(j["skill_better"] is True for j in judged),
        "tasks_lost": sum(j["skill_better"] is False for j in judged),
        "tasks_tied": sum(j["skill_better"] is None for j in judged),
        "judge_errors": sum(j["judge_errors"] for j in judged),
        "facts": facts,
        "by_rule": by_rule,
    }


def print_report(summary: dict) -> None:
    for name in ("baseline", "previous"):
        s = summary[f"vs_{name}"]
        print(f"\nCurrent skill vs {name}: won {s['tasks_won']}, lost {s['tasks_lost']}, "
              f"tied {s['tasks_tied']} tasks; {s['judge_errors']} judge errors")
        for rule_id, r in sorted(s["by_rule"].items()):
            print(f"  {r['skill_wins']:>3} / {r['other_wins']:>3} / {r['ties']:>3}  "
                  f"{rule_id}. {r['title'][:80]}")
        f = s["facts"]
        print(f"  {f['skill_wins']:>3} / {f['other_wins']:>3} / {f['ties']:>3}  "
              f"{FACTS_CHECK['title']}")
    print(f"\nMean words: {summary['mean_words']}")
    cost = summary["cost_usd"]
    print(f"Tokens: {summary['usage']}")
    print("Cost of this run: " + ("unknown price" if cost is None else f"${cost:.2f}"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--limit", type=int, help="Run only the first N matching tasks")
    parser.add_argument("--category", help="Only run this category")
    parser.add_argument("--ids", help="Comma-separated task ids, e.g. 41,42")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Writer model")
    parser.add_argument("--judge-model", default=DEFAULT_JUDGE_MODEL)
    parser.add_argument("--effort", default=DEFAULT_EFFORT, help="Effort for both models")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--concurrency", type=int, default=DEFAULT_CONCURRENCY,
                        help="Max API calls at once")
    args = parser.parse_args()

    load_dotenv(ROOT / ".env")
    ids = {part.strip() for part in args.ids.split(",")} if args.ids else None
    items = load_dataset(DATASET, args.limit, args.category, ids)
    if not items:
        print(f"No tasks found in {DATASET}", file=sys.stderr)
        return 1

    client = anthropic.Anthropic(max_retries=6)
    skill_text = SKILL.read_text()
    previous_text = PREVIOUS_SKILL.read_text()
    criteria = parse_criteria(skill_text)
    systems = {
        "baseline": BASELINE_SYSTEM,
        **{
            name: "Follow the plain-writing skill below exactly when you write.\n\n"
                  f"{text}\n\nReturn only the requested writing."
            for name, text in (("previous", previous_text), ("skill", skill_text))
        },
    }
    usage = Usage()
    slots = threading.Semaphore(max(1, args.concurrency))
    ctx = {
        "out": args.out,
        "criteria": criteria,
        "systems": systems,
        "model": args.model,
        "judge_model": args.judge_model,
        "run_key": hashlib.sha256(json.dumps(
            [systems, JUDGE_SYSTEM, FACTS_CHECK, args.model, args.judge_model, args.effort]
        ).encode()).hexdigest()[:16],
        "write": lambda system, messages: call(
            client, usage, slots, args.model, args.effort, system, messages),
        "judge": lambda prompt: call(
            client, usage, slots, args.judge_model, args.effort, JUDGE_SYSTEM,
            [{"role": "user", "content": prompt}], Verdict),
    }
    args.out.mkdir(parents=True, exist_ok=True)
    print(f"Running {len(items)} tasks on {len(criteria)} rules, "
          f"model={args.model} judge={args.judge_model} effort={args.effort}", flush=True)

    rows, failed = [], {}
    with ThreadPoolExecutor(max_workers=max(1, args.concurrency)) as pool:
        futures = {pool.submit(run_one_item, item, ctx): item["id"] for item in items}
        for future in as_completed(futures):
            try:
                rows.append(future.result())
            except (anthropic.AuthenticationError, anthropic.PermissionDeniedError):
                pool.shutdown(wait=False, cancel_futures=True)
                raise
            except Exception as exc:  # noqa: BLE001 - report the task and go on
                failed[futures[future]] = str(exc)
                print(f"ERROR {futures[future]}: {exc}", flush=True)

    summary = {
        "model": args.model,
        "judge_model": args.judge_model,
        "effort": args.effort,
        "n": len(rows),
        "failed": failed,
        "vs_baseline": summarize(rows, "judgment"),
        "vs_previous": summarize(rows, "judgment_vs_previous"),
        "mean_words": {
            name: round(sum(r["words"][name] for r in rows) / len(rows))
            for name in ("baseline", "previous", "skill")
        } if rows else {},
        "usage": usage.by_model,
        "cost_usd": usage.cost(),
    }
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    if rows:
        print_report(summary)
    return 1 if failed or not all(r["complete"] for r in rows) else 0


if __name__ == "__main__":
    raise SystemExit(main())
