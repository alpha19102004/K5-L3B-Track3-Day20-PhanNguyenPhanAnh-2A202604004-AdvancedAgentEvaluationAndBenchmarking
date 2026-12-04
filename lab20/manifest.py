"""Block 3.4 — build, validate and freeze baseline_manifest.yaml (Gate 4)."""
from __future__ import annotations

import hashlib
import json
import math
import re
import subprocess
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_CEILING
from pathlib import Path

import yaml

from .common import BENCH_DIR, CONFIG, HARNESS_DIR, ROOT, SLICES, load_yaml
from .preflight import check_lockfile, sha256_file, tree_sha256, verify_checksums, verify_harness_pin

SHA1_RE = re.compile(r"^[0-9a-f]{40}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
ICT = timezone(timedelta(hours=7))


def harness_commit_sha(path: Path = HARNESS_DIR) -> dict:
    """Commit SHA of the team harness.
    * inside a git work tree whose top level is this lab folder: ``git rev-parse HEAD`` + ``dirty`` =
      (``git status --porcelain -- <path>`` non-empty), source "git";
    * otherwise (e.g. a zip hand-out, or the lab unpacked inside some unrelated outer repository whose HEAD says
      nothing about this harness): sha1 of the tree_sha256 string of the harness folder, source "content-sha1",
      dirty False.
    Return {"sha": 40-hex, "source": ..., "dirty": bool}."""
    try:
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=path, capture_output=True, text=True,
                             check=True).stdout.strip()
        if Path(top).resolve() != ROOT.resolve():
            raise subprocess.CalledProcessError(1, "git")
        sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=path, capture_output=True, text=True,
                             check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "."], cwd=path, capture_output=True,
                               text=True, check=True).stdout.strip() != ""
        if SHA1_RE.match(sha):
            return {"sha": sha, "source": "git", "dirty": dirty}
    except (OSError, subprocess.CalledProcessError):
        pass
    return {"sha": hashlib.sha1(tree_sha256(path).encode()).hexdigest(), "source": "content-sha1", "dirty": False}


def compute_budget_cap(full_run_cost_usd: float, sprint_plan: dict) -> float:
    """Hard budget cap for N21-N23 = full_run_cost x (sum of sprint full_runs + regression_runs) x (1 + safety_margin),
    rounded UP to the next cent (beware float noise: round to 6 decimals before the ceiling)."""
    runs = sum(sprint["full_runs"] for sprint in sprint_plan["sprints"].values()) + sprint_plan["regression_runs"]
    total = full_run_cost_usd * runs * (1 + sprint_plan["safety_margin"])
    return float(Decimal(str(round(total, 6))).quantize(Decimal("0.01"), rounding=ROUND_CEILING))


def build_manifest(team_name: str, baseline: dict, exclusions: list[dict], k: int, n_trials: int,
                   harness: str = "team", simulator: str = "ref", model: str = "team",
                   frozen_at: str | None = None) -> dict:
    """Assemble the manifest following the template in the lab guide (same keys, same order).

    * benchmark.repo_commit_sha  <- PIN.json commit_sha (only if the tree hash still matches PIN.json, else raise)
    * benchmark.task_ids_sha256  <- sha256 of the ORIGINAL slices/retail_dev_task_ids.json (must match SHA256SUMS)
    * benchmark.total_tasks      <- number of ids in that file; also add evaluated_tasks (after exclusions)
    * harness.git_commit_sha     <- harness_commit_sha() (the team's own commit) + sha_source + dirty
    * harness.release_sha / release_tree_match <- agent_harness/PIN.json and verify_harness_pin(HARNESS_DIR)
    * harness.system_prompt_sha256 <- sha256 of the prompt file of the harness used for the baseline
    * models.*                   <- SNAPSHOT ids (never aliases) + params from config/models.yaml
    * protocol.hard_budget_cap_usd_n21_n23 <- compute_budget_cap(baseline full_run_cost_usd, sprint_plan)
    * baseline_metrics           <- rounded: rates 4 d.p., USD 4 d.p., seconds 2 d.p.
    * environment                <- python version, requirements.lock sha256 and the INSTALLED versions
                                    (check_lockfile); refuse to build if the lockfile check fails
    """
    registry = load_yaml(CONFIG / "models.yaml")
    guard = load_yaml(CONFIG / "eval_config.yaml")["guardrails"]
    pin = json.loads((BENCH_DIR / "PIN.json").read_text())
    rel = baseline["reliability"]
    econ = baseline["economics"]
    computed_tree = tree_sha256(BENCH_DIR)
    if computed_tree != pin["tree_sha256"]:
        raise ValueError("benchmark tree does not match PIN.json")
    checksums = verify_checksums(SLICES / "SHA256SUMS")
    if not checksums.get("retail_dev_task_ids.json") or not all(checksums.values()):
        raise ValueError("original slice checksums do not match SHA256SUMS")
    lock = check_lockfile(ROOT / "requirements.lock")
    if not lock["ok"]:
        raise ValueError("lockfile check failed: " + "; ".join(lock["mismatches"]))
    harness_pin = verify_harness_pin(HARNESS_DIR)
    if not harness_pin["ok"]:
        raise ValueError("harness does not match the instructor release at C-M1")
    commit = harness_commit_sha()
    if commit["dirty"]:
        raise ValueError("cannot freeze an uncommitted harness")
    task_ids_file = SLICES / "retail_dev_task_ids.json"
    data = json.loads(task_ids_file.read_text(encoding="utf-8"))
    ids = data["task_ids"] if isinstance(data, dict) else data
    evaluated_ids = set(ids) - {entry["id"] for entry in exclusions}
    if rel["N_tasks"] != len(evaluated_ids):
        raise ValueError("baseline task count does not agree with the exclusions")
    target, sim = registry["targets"][model], registry["simulators"][simulator]
    prompt = registry["harnesses"][harness]["system_prompt"]
    return {
        "team_name": team_name,
        "frozen_at": frozen_at or datetime.now(ICT).isoformat(timespec="seconds"),
        "benchmark": {
            "name": "tau2-bench-retail", "version": pin["version"], "upstream": pin["upstream"],
            "repo_commit_sha": pin["commit_sha"], "tree_sha256": computed_tree,
            "task_ids_file": "slices/retail_dev_task_ids.json", "task_ids_sha256": sha256_file(task_ids_file),
            "total_tasks": len(ids), "evaluated_tasks": len(evaluated_ids), "audit_exclusions": exclusions,
        },
        "harness": {
            "name": harness, "git_commit_sha": commit["sha"], "sha_source": commit["source"], "dirty": commit["dirty"],
            "release_sha": harness_pin["release_sha"], "release_tree_match": harness_pin["ok"],
            "system_prompt_file": prompt, "system_prompt_sha256": sha256_file(ROOT / prompt),
        },
        "models": {"target_model": target["snapshot"], "target_params": target["params"],
                   "user_simulator": sim["snapshot"], "user_simulator_params": sim["params"]},
        "protocol": {
            "k": k, "n_trials": n_trials, "seed": load_yaml(CONFIG / "eval_config.yaml")["seed"],
            "max_turns": guard["max_turns"], "request_timeout_sec": guard["request_timeout_sec"],
            "max_retries": guard["max_retries"],
            "hard_budget_cap_usd_n21_n23": compute_budget_cap(econ["full_run_cost_usd"],
                                                             load_yaml(CONFIG / "sprint_plan.yaml")),
        },
        "baseline_metrics": {
            "pass_1": round(rel["pass_1"], 4), "pass_k": round(rel["pass_k"], 4),
            "ci_95_pass_1": [round(x, 4) for x in rel["pass_1_wilson_ci"]],
            "ci_95_pass_k": [round(x, 4) for x in rel["pass_k_bootstrap_ci"]],
            "cost_per_solved_task_usd": round(econ["cost_per_solved_task_usd"], 4),
            "latency_per_solved_task_sec": round(econ["latency_per_solved_task_sec"], 2),
            "p50_latency_sec": round(econ["p50_latency_sec"], 2), "p95_latency_sec": round(econ["p95_latency_sec"], 2),
            "eval_overhead_usd": round(econ["eval_overhead_usd"], 4),
            "full_run_cost_usd": round(econ["full_run_cost_usd"], 4),
        },
        "environment": {"python": lock["python"], "requirements_lock_sha256": sha256_file(ROOT / "requirements.lock"),
                        "packages": lock["packages"]},
    }


def validate_manifest(m: dict) -> list[str]:
    """Gate 4 checks. Return problems (empty == OK):
      * team_name set and not a template placeholder (contains '<' or '>');
      * frozen_at parses as ISO-8601 WITH a timezone offset;
      * benchmark.repo_commit_sha and harness.git_commit_sha are 40 lowercase hex;
        benchmark.task_ids_sha256 and harness.system_prompt_sha256 are 64 lowercase hex;
      * models.target_model / models.user_simulator present and contain neither 'latest' nor 'preview';
      * protocol: 1 <= k <= n_trials (ints) and hard_budget_cap_usd_n21_n23 > 0;
      * baseline_metrics: pass_1, pass_k in [0, 1]; ci_95_pass_k = [lo, hi] with lo <= pass_k <= hi;
        cost/latency/overhead values >= 0;
      * every audit_exclusions entry has id and reason in {Ambiguous-Instruction, Checker-Bug}.
      * harness.dirty is not True: a manifest frozen from uncommitted harness changes is not reproducible.
    """
    if not isinstance(m, dict):
        return ["manifest must be an object"]
    problems = []
    name = m.get("team_name")
    if not isinstance(name, str) or not name.strip() or "<" in name or ">" in name:
        problems.append("team_name missing or a template placeholder")
    try:
        stamp = datetime.fromisoformat(m.get("frozen_at", ""))
        if stamp.utcoffset() is None:
            problems.append("frozen_at must include a timezone offset")
    except (TypeError, ValueError):
        problems.append("invalid frozen_at ISO-8601 timestamp")
    sections = {}
    for section in ("benchmark", "harness", "models", "protocol", "baseline_metrics"):
        value = m.get(section)
        if not isinstance(value, dict):
            problems.append(f"missing or invalid {section} section")
            value = {}
        sections[section] = value
    for section, key, pattern in (("benchmark", "repo_commit_sha", SHA1_RE),
                                   ("harness", "git_commit_sha", SHA1_RE),
                                   ("benchmark", "task_ids_sha256", SHA256_RE),
                                   ("harness", "system_prompt_sha256", SHA256_RE)):
        value = sections[section].get(key)
        if not isinstance(value, str) or not pattern.fullmatch(value):
            problems.append(f"invalid {section}.{key}")
    for key in ("target_model", "user_simulator"):
        value = sections["models"].get(key)
        if (not isinstance(value, str) or not value.strip() or "latest" in value.lower()
                or "preview" in value.lower()):
            problems.append(f"models.{key} must be an immutable snapshot")

    def number(value):
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)

    protocol = sections["protocol"]
    k, n = protocol.get("k"), protocol.get("n_trials")
    if type(k) is not int or type(n) is not int or not 1 <= k <= n:
        problems.append("protocol requires integer 1 <= k <= n_trials")
    cap = protocol.get("hard_budget_cap_usd_n21_n23")
    if not number(cap) or cap <= 0:
        problems.append("protocol budget cap must be positive and finite")
    base = sections["baseline_metrics"]
    for key in ("pass_1", "pass_k"):
        value = base.get(key)
        if not number(value) or not 0 <= value <= 1:
            problems.append(f"baseline_metrics.{key} must lie in [0, 1]")
    ci = base.get("ci_95_pass_k")
    if (not isinstance(ci, (list, tuple)) or len(ci) != 2 or not all(number(x) for x in ci)
            or not number(base.get("pass_k")) or not 0 <= ci[0] <= base["pass_k"] <= ci[1] <= 1):
        problems.append("ci_95_pass_k must contain pass_k and lie in [0, 1]")
    economic_keys = {"cost_per_solved_task_usd", "latency_per_solved_task_sec", "p95_latency_sec", "eval_overhead_usd"}
    economic_keys.update(key for key in base if key.endswith(("_usd", "_sec")))
    for key in sorted(economic_keys):
        value = base.get(key)
        if not number(value) or value < 0:
            problems.append(f"baseline_metrics.{key} must be non-negative and finite")
    excluded = sections["benchmark"].get("audit_exclusions")
    if not isinstance(excluded, list):
        problems.append("benchmark.audit_exclusions must be a list")
    else:
        for entry in excluded:
            if (not isinstance(entry, dict) or not isinstance(entry.get("id"), str) or not entry["id"].strip()
                    or entry.get("reason") not in {"Ambiguous-Instruction", "Checker-Bug"}):
                problems.append("invalid audit_exclusions entry (id/reason)")
    if sections["harness"].get("dirty") is True:
        problems.append("harness has uncommitted changes")
    return problems


def write_manifest(m: dict, path: Path) -> None:
    problems = validate_manifest(m)
    if problems:
        raise ValueError("manifest invalid:\n - " + "\n - ".join(problems))
    path.write_text("# Frozen baseline contract — Milestone C-M1. Do NOT edit by hand after the freeze.\n"
                    + yaml.safe_dump(m, sort_keys=False, allow_unicode=True), encoding="utf-8")
