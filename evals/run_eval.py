#!/usr/bin/env python3
"""Check what the plain-writing skill changes in a draft.

The writer drafts each task once, with no skill (before). The same model then
rewrites the draft with the skill (after). A judge runs one check per bullet in
SKILL.md on both texts. A check lists every violation with an exact quote, and
quotes that are not in the text are thrown out. Fewer is better.

Usage:
  cd evals
  uv sync
  uv run python run_eval.py --ids 37,50,59,68,69 --out outputs/pilot
  uv run python run_eval.py --out outputs/all

checks.json says what counts as a violation of each bullet. It must have exactly
one check per bullet, in the same words, or the run stops.

Finished work in --out is reused when nothing it depends on has changed. After an
edit to checks.json, only the checks run again and the texts are kept.
"""

from __future__ import annotations

import argparse
import hashlib
import json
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
CHECKS = EVALS / "checks.json"
DEFAULT_OUT = EVALS / "outputs" / "all"

DEFAULT_MODEL = "claude-opus-5-6"
DEFAULT_JUDGE_MODEL = "claude-sonnet-5-6"
DEFAULT_EFFORT = "medium"
DEFAULT_CONCURRENCY = 8
MAX_TOKENS = 16000  # Includes thinking tokens.

# Dollars per million input and output tokens, for the cost estimate.
PRICES = {
    "claude-opus-5-6": (4.0, 20.0),
    "claude-sonnet-5-6": (2.0, 10.0),
}

DRAFT_SYSTEM = (
    "You are a helpful writing assistant. Write a clear, complete response. "
    "Return only the requested writing."
)

JUDGE_SYSTEM = """You check one text against one writing rule and list every violation.

Check only this rule. Ignore every other writing preference, and do not suggest
improvements. In the rule, "you" is the writer and "I", "me", and "my" are the
user who gave the task.

For each violation, copy the exact words from the text into "quote", as short as
possible while still showing the violation, and say in one short sentence why it
breaks the rule. List each violation once. Report only clear violations: when you
are unsure, leave it out. An empty list is a good answer for a text that follows
the rule."""

# Judges skip some demonstratives when asked to find them, so code finds every
# candidate word and the judge only labels each one.
DEMONSTRATIVE = re.compile(r"\b(this|these|that|those)\b", re.IGNORECASE)
LABEL_SYSTEM = """You label how a word is used in a text. Each numbered item shows one
use of "this", "these", "that", or "those" in [[double brackets]] with the words
around it. Return one label for every number:
- demonstrative: it points at something, alone ("This prevents") or before a noun
  ("these rules")
- other: a conjunction ("says that"), a relative pronoun ("the tool that runs"),
  or any use inside a quotation from the source"""

REWRITE_PROMPT = (
    "Rewrite your last message so it follows the plain-writing skill. "
    "Return only the rewritten text."
)

VERSIONS = ("before", "after")


class Violation(BaseModel):
    quote: str
    reason: str


class Violations(BaseModel):
    violations: list[Violation]


class Label(BaseModel):
    number: int
    label: Literal["demonstrative", "other"]


class Labels(BaseModel):
    labels: list[Label]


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


def load_checks(skill_text: str) -> list[dict]:
    """Load one check per top-level bullet in the skill, and insist they match."""
    body = re.sub(r"\A---\n.*?\n---\n", "", skill_text, flags=re.DOTALL)
    rules = [
        re.sub(r"\s+", " ", match).strip()
        for match in re.findall(r"^- (.+(?:\n+  .+)*)", body, re.MULTILINE)
    ]
    checks = json.loads(CHECKS.read_text())
    if not rules or [check["rule"] for check in checks] != rules:
        raise SystemExit(
            f"checks.json must have one check per bullet in SKILL.md, in the same "
            f"words and order ({len(checks)} checks, {len(rules)} bullets)."
        )
    return [{"id": number, **check} for number, check in enumerate(checks, start=1)]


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
            raise RuntimeError(f"{model} returned no result")
        return response.parsed_output
    text = "".join(b.text for b in response.content if b.type == "text").strip()
    if not text:
        raise RuntimeError(f"{model} returned no text")
    return text


def normalize(text: str) -> str:
    """Drop markdown marks, quote styles, and spacing so quotes can be matched."""
    text = text.translate(str.maketrans("\u2018\u2019\u201c\u201d", "\'\'\"\""))
    return re.sub(r"\s+", " ", re.sub(r"[*_`#|]", "", text)).strip().lower()


def quote_found(quote: str, text: str) -> bool:
    parts = [normalize(p).strip(" .,;:") for p in re.split(r"\.\.\.|\u2026|\n", quote)]
    parts = [part for part in parts if part]
    return bool(parts) and all(part in normalize(text) for part in parts)


def label_demonstratives(ask, item: dict, text: str) -> list[dict]:
    matches = list(DEMONSTRATIVE.finditer(text))
    if not matches:
        return []
    uses = "\n".join(
        f"{n}. {text[max(0, m.start() - 80):m.start()]}[[{m.group()}]]"
        f"{text[m.end():m.end() + 60]}".replace("\n", " ")
        for n, m in enumerate(matches, start=1)
    )
    prompt = (f"<task_prompt>\n{item['prompt']}\n</task_prompt>\n\n"
              f"<text>\n{text}\n</text>\n\n<uses>\n{uses}\n</uses>")
    labels = ask(prompt, LABEL_SYSTEM, Labels).labels
    if sorted(label.number for label in labels) != list(range(1, len(matches) + 1)):
        raise RuntimeError("judge did not label every use exactly once")
    found = []
    for label in sorted(labels, key=lambda label: label.number):
        if label.label == "demonstrative":
            start = matches[label.number - 1].start()
            found.append({"quote": " ".join(text[start:].split()[:4]),
                          "reason": "Used as a demonstrative."})
    return found


def run_check(ask, check: dict, item: dict, text: str, user_messages: str) -> dict:
    earlier = ""
    if "original words" in check["rule"] and user_messages:
        earlier = f"<earlier_user_messages>\n{user_messages}\n</earlier_user_messages>\n\n"
    prompt = (
        f"{earlier}<task_prompt>\n{item['prompt']}\n</task_prompt>\n\n"
        f"<text>\n{text}\n</text>\n\n<rule>\n{check['rule']}\n</rule>\n\n"
        f"<violation>\n{check['violation']}\n</violation>\n\n"
        f"<not_a_violation>\n{check['not_a_violation']}\n</not_a_violation>"
    )
    for attempt in range(2):
        try:
            if "demonstrative" in check["rule"]:
                found = label_demonstratives(ask, item, text)
            else:
                found = [v.model_dump()
                         for v in ask(prompt, JUDGE_SYSTEM, Violations).violations]
            break
        except (RuntimeError, ValidationError) as exc:
            if attempt == 1:
                return {"id": check["id"], "error": str(exc), "violations": [],
                        "dropped": []}
    return {
        "id": check["id"],
        "violations": [v for v in found if quote_found(v["quote"], text)],
        "dropped": [v for v in found if not quote_found(v["quote"], text)],
    }


def run_one_item(item: dict, ctx: dict) -> dict:
    path = ctx["out"] / f"{item['id']}.json"
    saved = json.loads(path.read_text()) if path.exists() else {}
    messages = build_messages(item)
    input_key = key_of(messages)
    # Old rows store the prompt, but only the file name for a history.
    same_prompt_only = ("input_key" not in saved and not saved.get("history_file")
                        and not item.get("history_file") and saved.get("prompt") == item["prompt"])
    if saved.get("input_key") != input_key and not same_prompt_only:
        saved = {}
    saved_keys = saved.get("write_keys", {})
    texts = {name: saved["texts"][name] for name in VERSIONS
             if saved_keys.get(name) == ctx["write_keys"][name]}
    if "before" not in texts:
        texts.pop("after", None)  # A new draft needs a new rewrite.
    missing = [name for name in VERSIONS if name not in texts]
    if (not missing and saved.get("check_key") == ctx["check_key"]
            and saved.get("complete")):
        print(f"reuse {item['id']}", flush=True)
        return saved

    if missing:
        if "before" in missing:
            texts["before"] = ctx["write"](ctx["systems"]["before"], messages)
        texts["after"] = ctx["write"](ctx["systems"]["after"], [
            *messages,
            {"role": "assistant", "content": texts["before"]},
            {"role": "user", "content": REWRITE_PROMPT},
        ])
    row = {
        "id": item["id"],
        "category": item.get("category", ""),
        "prompt": item["prompt"],
        "history_file": item.get("history_file"),
        "model": ctx["model"],
        "judge_model": ctx["judge_model"],
        "input_key": input_key,
        "write_keys": ctx["write_keys"],
        "texts": texts,
        "words": {name: len(text.split()) for name, text in texts.items()},
    }
    # Keep the finished checks of a text that has not changed.
    kept = {name: saved["checks"][name] for name in VERSIONS
            if name not in missing and saved.get("check_key") == ctx["check_key"]
            and name in saved.get("checks", {})
            and not any("error" in result for result in saved["checks"][name])}

    # Save the texts first, so a failed check never costs a rewrite.
    row.update(checks=kept, check_key=ctx["check_key"], complete=False)
    path.write_text(json.dumps(row, indent=2) + "\n")

    # The history stops before the task prompt, which the judge sees on its own.
    user_messages = "\n\n".join(
        m["content"] for m in load_history_messages(item) if m["role"] == "user"
    )
    with ThreadPoolExecutor(max_workers=len(VERSIONS) * len(ctx["checks"])) as pool:
        running = {
            name: [pool.submit(run_check, ctx["judge"], check, item, texts[name],
                               user_messages) for check in ctx["checks"]]
            for name in VERSIONS if name not in kept
        }
        row["checks"] = {name: kept[name] if name in kept
                         else [f.result() for f in running[name]]
                         for name in VERSIONS}
    row["complete"] = not any(
        "error" in result for results in row["checks"].values() for result in results
    )
    path.write_text(json.dumps(row, indent=2) + "\n")
    print(f"done {item['id']} violations: " + ", ".join(
        f"{name} {sum(len(c['violations']) for c in row['checks'][name])}"
        for name in VERSIONS), flush=True)
    return row


def summarize(rows: list[dict], checks: list[dict]) -> dict:
    """For each check and version, count violations and texts with none."""
    by_check = []
    for index, check in enumerate(checks):
        counts = {}
        for name in VERSIONS:
            results = [row["checks"][name][index] for row in rows]
            counts[name] = {
                "violations": sum(len(r["violations"]) for r in results),
                "clean_texts": sum(
                    not r["violations"] and "error" not in r for r in results),
                "dropped": sum(len(r["dropped"]) for r in results),
                "errors": sum("error" in r for r in results),
            }
        by_check.append({"id": check["id"], "name": check["name"], **counts})
    return {
        "n": len(rows),
        "by_check": by_check,
        "mean_words": {
            name: round(sum(row["words"][name] for row in rows) / len(rows))
            for name in VERSIONS
        } if rows else {},
    }


def print_report(summary: dict) -> None:
    print(f"\nViolations over {summary['n']} texts per version (texts with none)")
    print(f"{'':<30}" + "".join(f"{name:>14}" for name in VERSIONS))
    for row in summary["by_check"]:
        cells = "".join(
            f"{row[name]['violations']:>9} ({row[name]['clean_texts']})" + " "
            for name in VERSIONS)
        print(f"{row['id']:>2}. {row['name']:<26}{cells}")
    dropped = sum(row[name]["dropped"] for row in summary["by_check"] for name in VERSIONS)
    errors = sum(row[name]["errors"] for row in summary["by_check"] for name in VERSIONS)
    print(f"\nThrown out because the quote was not in the text: {dropped}. "
          f"Failed checks: {errors}.")
    print(f"Mean words: {summary['mean_words']}")
    print(f"Tokens: {summary['usage']}")
    cost = summary["cost_usd"]
    print("Cost of this run: " + ("unknown price" if cost is None else f"${cost:.2f}"))


def key_of(*parts) -> str:
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()[:16]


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
    checks = load_checks(skill_text)
    systems = {
        "before": DRAFT_SYSTEM,
        "after": "Follow the plain-writing skill below exactly when you write.\n\n"
                 f"{skill_text}",
    }
    usage = Usage()
    slots = threading.Semaphore(max(1, args.concurrency))
    ctx = {
        "out": args.out,
        "checks": checks,
        "systems": systems,
        "model": args.model,
        "judge_model": args.judge_model,
        "write_keys": {
            "before": key_of(systems["before"], args.model, args.effort),
            "after": key_of(systems["after"], REWRITE_PROMPT, args.model, args.effort),
        },
        "check_key": key_of(JUDGE_SYSTEM, LABEL_SYSTEM, checks, args.judge_model, args.effort),
        "write": lambda system, messages: call(
            client, usage, slots, args.model, args.effort, system, messages),
        "judge": lambda prompt, system, schema: call(
            client, usage, slots, args.judge_model, args.effort, system,
            [{"role": "user", "content": prompt}], schema),
    }
    args.out.mkdir(parents=True, exist_ok=True)
    print(f"Running {len(items)} tasks with {len(checks)} checks per text, "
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
        "failed": failed,
        **summarize(rows, checks),
        "usage": usage.by_model,
        "cost_usd": usage.cost(),
    }
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    if rows:
        print_report(summary)
    return 1 if failed or not all(r["complete"] for r in rows) else 0


if __name__ == "__main__":
    raise SystemExit(main())
