"""Independent replication benchmark (rep-v1).

Disjoint-by-construction from oracle.judge.generate_benchmark:
different ID namespace (rep-*), different content families (HR/orders SQL,
invoice/email extraction, review/meeting summarization, kata code tasks),
different gold values, different seed stream. Same experimental dimensions:
4 skills x 50, difficulty 40/40/20, 20% hidden holdout.
"""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal
from pathlib import Path

from agentmarket.core.models import Task
from agentmarket.core.rng import SeededRNG

REPLICATION_VERSION = "rep-v1"
REPLICATION_SEED = 7
SKILLS = ("sql", "extraction", "summarization", "code")

SQL_TABLES = ("employees", "orders")
EXT_DOMAINS = ("invoice", "email")
SUM_DOMAINS = ("review", "meeting")
KATAS = ("palindrome", "fizzbuzz", "reverse-words")

FIRST = ("Amina", "Bruno", "Chidi", "Dora", "Elif", "Farah", "Gus", "Hana")
DEPTS = ("sales", "eng", "support", "finance")
PRODUCTS = ("widget", "gadget", "sprocket", "cog")
VENDORS = ("Acme Corp", "Globex", "Initech", "Umbrella", "Hooli")


def _sql_task(i: int, difficulty: str, hidden: bool, rng: SeededRNG) -> Task:
    table = SQL_TABLES[i % 2]
    if difficulty == "easy":
        dept = DEPTS[i % 4]
        salary = 50_000 + (i * 137) % 40_000
        payload = {
            "table": table,
            "question": f"List {table} in {dept} earning over {salary}",
            "gold_rows": [[FIRST[i % 8], dept, salary + 500]],
            "difficulty": difficulty,
            "hidden": hidden,
            "domain": f"hr/{table}",
            "version": REPLICATION_VERSION,
        }
    elif difficulty == "medium":
        prod = PRODUCTS[i % 4]
        qty = 1 + (i * 13) % 20
        payload = {
            "table": "orders+products",
            "question": f"Join orders with products for {prod} with qty over {qty}",
            "gold_rows": [[prod, qty + 1, (i * 29) % 900 + 100]],
            "difficulty": difficulty,
            "hidden": hidden,
            "domain": "sales/join",
            "version": REPLICATION_VERSION,
        }
    else:
        dept = DEPTS[(i + 1) % 4]
        payload = {
            "table": table,
            "question": f"Average salary by department for {dept} cohort {i}",
            "gold_rows": [[dept, 60_000 + (i * 251) % 30_000]],
            "difficulty": difficulty,
            "hidden": hidden,
            "domain": "hr/aggregate",
            "version": REPLICATION_VERSION,
        }
    return Task(
        id=f"rep-sql-{i:02d}",
        skill="sql",
        payload=payload,
        budget=Decimal("100"),
        q_min=0.7,
        poster_id="replication",
    )


def _extraction_task(i: int, difficulty: str, hidden: bool, rng: SeededRNG) -> Task:
    domain = EXT_DOMAINS[i % 2]
    vendor = VENDORS[(i + 2) % 5]
    amount = round(100 + (i * 37) % 900 + rng.random(), 2)
    gold: dict[str, object]
    if difficulty == "easy":
        gold = {"vendor": vendor}
        doc = f"Invoice from {vendor} #{1000 + i}."
    elif difficulty == "medium":
        gold = {"vendor": vendor, "amount": amount}
        doc = f"Invoice from {vendor} #{1000 + i} totalling ${amount}."
    else:
        gold = {"vendor": vendor, "amount": amount, "date": f"2026-{(i % 12) + 1:02d}-15"}
        doc = f"Email: {vendor} billed ${amount} due 2026-{(i % 12) + 1:02d}-15 (ref {2000 + i})."
    return Task(
        id=f"rep-ext-{i:02d}",
        skill="extraction",
        payload={
            "document": doc,
            "gold": gold,
            "difficulty": difficulty,
            "hidden": hidden,
            "domain": f"biz/{domain}",
            "version": REPLICATION_VERSION,
        },
        budget=Decimal("100"),
        q_min=0.7,
        poster_id="replication",
    )


def _summarization_task(i: int, difficulty: str, hidden: bool, rng: SeededRNG) -> Task:
    domain = SUM_DOMAINS[i % 2]
    prod = PRODUCTS[(i + 1) % 4]
    if difficulty == "easy":
        passage = f"The {prod} works well. Battery lasts two days. Delivery took {2 + i % 5} days."
        gold = f"{prod} works well; battery two days"
    elif difficulty == "medium":
        passage = (
            f"Team discussed {prod} launch (owner {FIRST[i % 8]}). Risks: supply of cogs, "
            f"holiday freeze. Decision: ship beta to {5 + i % 10} customers, review in two weeks."
        )
        gold = f"ship {prod} beta; review in two weeks"
    else:
        passage = (
            f"Minutes: {prod} Q3 review. {FIRST[i % 8]} reported churn down {(i % 7) + 1}pts; "
            f"{FIRST[(i + 3) % 8]} flagged returns up. Action: audit batch {3000 + i}, "
            f"owner {FIRST[(i + 5) % 8]}, deadline Friday. Budget held."
        )
        gold = f"audit batch {3000 + i}; budget held"
    return Task(
        id=f"rep-sum-{i:02d}",
        skill="summarization",
        payload={
            "passage": passage,
            "gold": gold,
            "difficulty": difficulty,
            "hidden": hidden,
            "domain": f"text/{domain}",
            "version": REPLICATION_VERSION,
        },
        budget=Decimal("100"),
        q_min=0.7,
        poster_id="replication",
    )


def _code_task(i: int, difficulty: str, hidden: bool, rng: SeededRNG) -> Task:
    kata = KATAS[i % 3]
    if kata == "palindrome":
        tests = ["t1", "t2"] if difficulty == "easy" else ["t1", "t2", "t3"]
        spec = f"is_palindrome_{i}: ignore case{' and spaces' if difficulty != 'easy' else ''}"
    elif kata == "fizzbuzz":
        tests = ["t1", "t2"] if difficulty == "easy" else ["t1", "t2", "t3"]
        spec = f"fizzbuzz_{i}: multiples of {3 + i % 4} and {5 + i % 3}"
    else:
        tests = ["t1", "t2"] if difficulty == "easy" else ["t1", "t2", "t3"]
        spec = f"reverse_words_{i}: preserve punctuation {i % 2 == 0}"
    if difficulty == "hard":
        tests = [*tests, "t4"]
    return Task(
        id=f"rep-code-{i:02d}",
        skill="code",
        payload={
            "spec": spec,
            "kata": kata,
            "tests": tests,
            "difficulty": difficulty,
            "hidden": hidden,
            "domain": f"kata/{kata}",
            "version": REPLICATION_VERSION,
        },
        budget=Decimal("100"),
        q_min=0.7,
        poster_id="replication",
    )


_BUILDERS = {
    "sql": _sql_task,
    "extraction": _extraction_task,
    "summarization": _summarization_task,
    "code": _code_task,
}


def generate_replication_benchmark(seed: int = REPLICATION_SEED) -> list[Task]:
    """200 tasks: 4 skills x 50, difficulty 20/20/10, 10 hidden per skill."""
    rng = SeededRNG(seed=seed)
    tasks: list[Task] = []
    for skill in SKILLS:
        order = list(range(50))
        rng.shuffle(order)
        hidden_set = set(order[:10])
        for i in range(50):
            difficulty = "easy" if i < 20 else "medium" if i < 40 else "hard"
            tasks.append(_BUILDERS[skill](i, difficulty, i in hidden_set, rng))
    return tasks


def rep_to_sim_tasks(tasks: list[Task]) -> list[dict[str, object]]:
    """Map replication tasks to simulator dicts (skill/difficulty/value)."""
    return [
        {"id": t.id, "skill": t.skill, "difficulty": str(t.payload["difficulty"]), "value": 1.0}
        for t in tasks
    ]


def write_v1(root: str = "benchmarks/replication/v1") -> str:
    """Materialize versioned replication set (tasks.jsonl + checksums)."""
    tasks = generate_replication_benchmark()
    dest = Path(root)
    dest.mkdir(parents=True, exist_ok=True)
    lines = []
    for t in tasks:
        lines.append(
            json.dumps(
                {
                    "id": t.id,
                    "skill": t.skill,
                    "payload": {
                        k: (str(v) if isinstance(v, Decimal) else v) for k, v in t.payload.items()
                    },
                    "budget": str(t.budget),
                    "q_min": t.q_min,
                },
                sort_keys=True,
            )
        )
    (dest / "tasks.jsonl").write_text("\n".join(lines) + "\n", newline="\n")
    sha = hashlib.sha256((dest / "tasks.jsonl").read_bytes()).hexdigest()
    (dest / "checksums.sha256").write_text(f"{sha}  tasks.jsonl\n")
    (dest / "VERSION").write_text(f"{REPLICATION_VERSION} seed={REPLICATION_SEED} n=200\n")
    return str(dest)
