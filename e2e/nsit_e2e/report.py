"""The per-assertion PASS/FAIL table and the dated results file that keeps every run."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List


@dataclass
class Row:
    when: str
    name: str
    passed: bool
    detail: str


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def table(rows: List[Row]) -> str:
    lines = ["| # | When | Assertion | Result | Detail |", "|---|---|---|---|---|"]
    for i, row in enumerate(rows, 1):
        lines.append(f"| {i} | {_cell(row.when)} | {_cell(row.name)} | "
                     f"{'PASS' if row.passed else 'FAIL'} | {_cell(row.detail)} |")
    return "\n".join(lines) + "\n"


def append(results_dir: Path, scenario: str, date: str, text: str) -> Path:
    results_dir.mkdir(parents=True, exist_ok=True)
    path = results_dir / f"{date}-{scenario}.md"
    with path.open("a", encoding="utf-8") as f:
        if f.tell() == 0:
            f.write(f"# {scenario} runs\n\nEach run is appended; the newest is last.\n")
        f.write("\n" + text)
    return path
