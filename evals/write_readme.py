#!/usr/bin/env python3
"""Write evals/README.md from the latest output summaries and samples."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATASET = ROOT / "dataset.jsonl"
CHECKS = ROOT / "checks.json"
VERSIONS = ("baseline", "previous", "skill")
README = ROOT / "README.md"
OUTPUTS = ROOT / "outputs"
RESULT_DIRS = (OUTPUTS / "all",)
EXCERPT_CHARS = 900
# GitHub sizes HTML tables to the longest line. Long paragraphs in the
# baseline column then stretch the page. Wrap cells so each column stays
# about one third of the README width.
CELL_WRAP = 40
SAMPLES = (
    ("59", "Coding wrap-up"),
    ("37", "Webhook notes"),
    ("68", "Swordfish essay"),
    ("69", "Traffic essay"),
    ("71", "Antibiotics and colds"),
    ("67", "Engineering brief"),
)


def load_json(path: Path) -> dict | None:
    if not path.exists():
        return None
    return json.loads(path.read_text())


def load_dataset() -> dict[str, dict]:
    items = {}
    with DATASET.open() as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            item = json.loads(line)
            items[item["id"]] = item
    return items


def load_results() -> dict[str, dict]:
    """Load per-item result files. Later dirs override earlier ones."""
    results: dict[str, dict] = {}
    for out_dir in RESULT_DIRS:
        if not out_dir.is_dir():
            continue
        for path in sorted(out_dir.glob("[0-9][0-9].json")):
            row = load_json(path)
            if row and row.get("complete"):
                results[row["id"]] = row
    return results


def raw_text(item: dict) -> str | None:
    prompt = item.get("prompt") or ""
    for marker in ("Wrap-up:\n", "Text:\n", "Excerpt:\n"):
        if marker in prompt:
            return prompt.split(marker, 1)[1].strip()
    return None


def excerpt(text: str, limit: int | None = EXCERPT_CHARS) -> str:
    text = (text or "").strip()
    if limit is None or len(text) <= limit:
        return text
    return text[:limit].rstrip() + "\n\n[...]"


def violations(row: dict, name: str) -> int:
    return sum(len(check["violations"]) for check in row["checks"][name])


def html_table(headers: list[str], rows: list[list[str]]) -> str:
    lines = ["<table>", "<thead>", "<tr>"]
    lines.extend(f"<th>{html_escape(header)}</th>" for header in headers)
    lines.extend(["</tr>", "</thead>", "<tbody>"])
    for row in rows:
        lines.append("<tr>")
        lines.extend(f"<td>{html_escape(cell)}</td>" for cell in row)
        lines.append("</tr>")
    lines.extend(["</tbody>", "</table>"])
    return "\n".join(lines)


def results_table(rows: list[dict]) -> str:
    names = [check["name"] for check in json.loads(CHECKS.read_text())]
    table = []
    for index, name in enumerate(names):
        cells = [f"{index + 1}. {name}"]
        for version in VERSIONS:
            found = [len(row["checks"][version][index]["violations"]) for row in rows]
            cells.append(f"{sum(found)} ({found.count(0)})")
        table.append(cells)
    return html_table(["Check", "No skill", "Previous skill", "Current skill"], table)


def html_escape(text: str) -> str:
    return (
        (text or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def sample_title(item_id: str, item: dict) -> str:
    source = item.get("source") or {}
    return (
        source.get("task")
        or source.get("title")
        or item.get("source_key")
        or item.get("category")
        or item_id
    )


def wrap_lines(text: str, width: int = CELL_WRAP) -> str:
    """Break long lines on word boundaries so table columns stay narrow."""
    wrapped: list[str] = []
    for paragraph in (text or "").split("\n"):
        if not paragraph:
            wrapped.append("")
            continue
        current: list[str] = []
        current_len = 0
        for raw_word in paragraph.split():
            for word in _chunks(raw_word, width):
                extra = len(word) + (1 if current else 0)
                if current and current_len + extra > width:
                    wrapped.append(" ".join(current))
                    current = [word]
                    current_len = len(word)
                else:
                    current.append(word)
                    current_len += extra
        if current:
            wrapped.append(" ".join(current))
    return "\n".join(wrapped)


def _chunks(word: str, width: int) -> list[str]:
    if len(word) <= width:
        return [word]
    return [word[i : i + width] for i in range(0, len(word), width)]


def table_cell(text: str, limit: int | None = EXCERPT_CHARS) -> str:
    body = html_escape(wrap_lines(excerpt(text, limit))).replace("\n", "<br>")
    return f'<td valign="top" width="33%">{body}</td>'


def sample_input(item: dict, row: dict) -> tuple[str, str]:
    """Return (kind, text). kind is rewrite or draft."""
    source = raw_text(item)
    if source:
        return "rewrite", source
    return "draft", item.get("prompt") or row.get("prompt") or ""


def examples_group_table(
    samples: list[tuple[str, str]],
    dataset: dict[str, dict],
    results: dict[str, dict],
    first_header: str,
) -> str:
    lines = [
        "<table>",
        "<thead>",
        "<tr>",
        f'<th width="33%">{html_escape(first_header)}</th>',
        '<th width="33%">Baseline (no skill)</th>',
        '<th width="33%">Skill-based</th>',
        "</tr>",
        "</thead>",
        "<tbody>",
    ]
    for item_id, label in samples:
        row = results.get(item_id)
        if not row:
            continue
        item = dataset.get(item_id) or {}
        title = sample_title(item_id, item)
        _kind, source = sample_input(item, row)
        lines.extend(
            [
                "<tr>",
                '<td colspan="3">',
                f"<strong>{html_escape(label)}</strong>, task {item_id}, ",
                f"<code>{html_escape(title)}</code>. ",
                f"Violations: {violations(row, 'baseline')} with no skill, "
                f"{violations(row, 'skill')} with the skill.",
                "</td>",
                "</tr>",
                "<tr>",
                table_cell(source),
                table_cell(row["texts"]["baseline"]),
                table_cell(row["texts"]["skill"]),
                "</tr>",
            ]
        )
    lines.extend(["</tbody>", "</table>"])
    return "\n".join(lines)


def examples_tables(dataset: dict[str, dict], results: dict[str, dict]) -> str:
    rewrite = []
    draft = []
    for item_id, label in SAMPLES:
        if item_id not in results:
            continue
        item = dataset.get(item_id) or {}
        kind, _text = sample_input(item, results[item_id])
        if kind == "rewrite":
            rewrite.append((item_id, label))
        else:
            draft.append((item_id, label))
    parts = []
    if rewrite:
        parts.extend(
            [
                "### Rewrite tasks",
                "",
                "These start from existing text. The first column is that original writing.",
                "",
                examples_group_table(rewrite, dataset, results, "Original writing"),
                "",
            ]
        )
    if draft:
        parts.extend(
            [
                "### Write-from-scratch tasks",
                "",
                "These start from a prompt. There is no original writing, so the first",
                "column is the prompt.",
                "",
                examples_group_table(draft, dataset, results, "Prompt"),
                "",
            ]
        )
    return "\n".join(parts).rstrip()


def main() -> None:
    dataset = load_dataset()
    results = load_results()
    rows = [results[i] for i in dataset if i in results]

    parts = [
        "# Plain-writing evals",
        "",
        "These evals ask whether giving `SKILL.md` to a writer produces text that",
        "follows the plain-writing rules better than a writer that does not see",
        "the skill, or that sees the previous version of the skill.",
        "",
        "## Eval procedure",
        "",
        "### Dataset",
        "",
        f"`dataset.jsonl` has {len(dataset)} writing tasks.",
        "",
        "Each task gives the writer all the context it needs, so a problem in",
        "the text is a writing problem.",
        "",
        "- `23`, `37`, `67`: short prompts that list the facts to cover.",
        "- `48`–`50`: support-agent histories. The writer writes a handoff note.",
        "- `55`, `59`, `62`: Claude Fable 5 coding-agent traces. The writer sees",
        "  the full trace and is asked to rewrite the longest wrap-up.",
        "- `68`–`73`: essays and explanations on well-known topics.",
        "",
        "For a history task, we load a conversation from `sources/` and append",
        "the prompt as the last user turn. Fable traces are rebuilt with",
        "`uv run python build_fable_histories.py`.",
        "",
        "### Baseline",
        "",
        "The same user messages are sent to the writer with a short system prompt:",
        "write a clear, complete response, and return only the requested writing.",
        "The writer does not see `SKILL.md`.",
        "",
        "### Skill condition",
        "",
        "The same user messages are sent again, to the same model, with `SKILL.md`",
        "in the system prompt. The writer is told to follow those rules. It does",
        "not see the baseline output.",
        "",
        "### Previous skill",
        "",
        "The same user messages are sent a third time with `skills/previous.md`, the",
        "version of the skill before the current one.",
        "",
        "### How it is judged",
        "",
        "The judge runs one check per bullet in `SKILL.md`, on one text at a time,",
        "and it does not know which version wrote the text. `checks.json` says what",
        "counts as a violation of each bullet. The judge lists every violation with an",
        "exact quote, and a quote that is not in the text is thrown out. For the bullet",
        "about the user's original words, the judge also sees the earlier user messages.",
        "For demonstratives, code finds every candidate word and the judge labels each.",
        "",
        "The default writer is `claude-opus-5-6` and the default judge is",
        "`claude-sonnet-5-6`, so a model does not judge its output. Override them with",
        "`--model` and `--judge-model`.",
        "",
        "## How to run",
        "",
        "```",
        "cd evals",
        "uv sync",
        "uv run python run_eval.py --ids 05,12,32,50,59 --out outputs/pilot",
        "uv run python run_eval.py --out outputs/all",
        "uv run python write_readme.py",
        "```",
        "",
        "Put `ANTHROPIC_API_KEY` in a `.env` file at the repo root. Outputs land in",
        "`outputs/` and are gitignored. A stopped run reuses its finished tasks.",
        "`write_readme.py` reads `outputs/all` and writes this README.",
        "",
    ]

    if rows:
        missing = [i for i in dataset if i not in results]
        parts.extend(
            [
                "## Latest results",
                "",
                f"Combined from `{len(results)}` of `{len(dataset)}` writing tasks.",
                "",
                f"Writer: `{rows[0]['model']}`. Judge: `{rows[0]['judge_model']}`.",
                "",
                "Each cell is the number of violations found, then the number of texts",
                "with none in parentheses.",
                "",
                results_table(rows),
                "",
            ]
        )
        if missing:
            parts.extend(
                [
                    f"Missing task results: {', '.join(missing)}.",
                    "",
                ]
            )
        if any(item_id in results for item_id, _label in SAMPLES):
            parts.extend(
                [
                    "## Examples",
                    "",
                    "Some tasks rewrite existing text. Some tasks write from scratch.",
                    "The first column is original writing for a rewrite, and the prompt",
                    "for a write-from-scratch task. Long texts are cut after about",
                    f"{EXCERPT_CHARS} characters.",
                    "",
                    examples_tables(dataset, results),
                    "",
                ]
            )
    else:
        parts.extend(
            [
                "## Latest results",
                "",
                "No task outputs yet. Run the commands in How to run, then",
                "`uv run python write_readme.py`.",
                "",
            ]
        )

    README.write_text("\n".join(parts).rstrip() + "\n")
    print(f"Wrote {README} from {len(results)} item results")


if __name__ == "__main__":
    main()
