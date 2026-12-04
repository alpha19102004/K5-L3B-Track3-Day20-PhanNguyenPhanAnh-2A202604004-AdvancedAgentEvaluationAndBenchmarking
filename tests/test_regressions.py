"""Boundary cases for audit precedence, paired OFAT runs and reproducible costs."""
from __future__ import annotations

import copy
import json

import pytest

from benchmarks.tau2_bench_lite import fresh_db_hash, load_tasks
from lab20 import audit, failures, manifest, metrics, ofat, preflight
from lab20.common import CALIBRATION, CONFIG, FAILURE_BUCKETS, load_yaml, read_jsonl, write_jsonl


@pytest.fixture
def rules():
    return load_yaml(CONFIG / "audit_rules.yaml")


def test_successful_replay_ignores_a_failed_write_that_would_change_the_answer():
    task = next(t for t in load_tasks().values() if t["golden_actions"])
    action = task["golden_actions"][0]
    traj = {"messages": [
        {"role": "assistant", "tool_calls": [{"id": "bad", **action}]},
        {"role": "tool", "tool_call_id": "bad", "content": "Error: 429 Too Many Requests"},
    ]}
    assert audit.replay_end_state_hash(traj) == fresh_db_hash()


def test_recovered_infra_error_is_only_a_flake_when_strict_replay_failed(rules):
    traj = {"initial_db_hash": fresh_db_hash(), "messages": [
        {"role": "tool", "tool_call_id": "read", "content": "Error: TimeoutError"},
    ]}
    assert audit.env_flake_evidence(traj, True, fresh_db_hash(), rules) is None
    assert audit.env_flake_evidence(traj, False, fresh_db_hash(), rules)
    traj["initial_db_hash"] = "dirty"
    assert "dirty" in audit.env_flake_evidence(traj, True, fresh_db_hash(), rules)


def test_uncertainty_without_divergent_end_states_does_not_exclude_task(rules):
    trajs = read_jsonl(CALIBRATION / "retail_60_trajectories.jsonl")
    original = next(t for t in trajs if t["trajectory_id"] == "traj_000")
    one, two = copy.deepcopy(original), copy.deepcopy(original)
    one["trajectory_id"], two["trajectory_id"] = "one", "two"
    one["messages"][0]["content"] += " I'm not sure."
    rows = audit.label_trajectories([one, two], load_tasks(), rules)
    assert [r["audit_label"] for r in rows] == ["Valid", "Valid"]


def test_fallback_counts_consecutive_failures_and_budget_strictly():
    health = [{"ts": f"2026-12-03T13:{minute:02d}:00+07:00", "ok": ok}
              for minute, ok in [(0, False), (8, False), (9, True), (16, False), (24, False)]]
    fallback, reason = preflight.should_fallback(list(reversed(health)), 15, 15)
    assert fallback is False and "8.0 min" in reason
    assert preflight.should_fallback(health, 15.001, 15)[0] is True


def test_ofat_rejects_equal_summary_hashes_with_different_logged_tasks(tmp_path, monkeypatch):
    task_file = tmp_path / "tasks.json"
    task_file.write_text(json.dumps(["retail_001"]))
    calls = []

    def fake_run(benchmark, task_ids_file, n_trials, budget, output_dir, **config):
        calls.append(config)
        write_jsonl(output_dir / "results.jsonl", [{
            "task_id": "retail_001" if len(calls) == 1 else "retail_002",
            "trial": 0, "attempt": 0, "status": "pass",
        }])
        return {"stopped_early": False, "task_set_sha256": ofat.task_set_sha256(["retail_001"])}

    monkeypatch.setattr(ofat, "run_eval", fake_run)
    with pytest.raises(ValueError, match="task/trial"):
        ofat.run_ofat(task_file, 1, 15, tmp_path / "ofat")
    assert len(calls) == 2


def test_failure_schema_error_can_recover_but_policy_is_checked_before_each_write(rules):
    task = next(t for t in load_tasks().values() if t["category"] == "cancel_refuse")
    action = {"name": "cancel_pending_order", "arguments": {
        "order_id": task["intents"][0]["order_id"], "reason": task["intents"][0]["reason"]}}
    rec = {"status": "fail", "termination_reason": "agent_transfer", "messages": [
        {"role": "assistant", "tool_calls": [{"id": "first", **action}]},
        {"role": "tool", "tool_call_id": "first", "content": "Error: missing argument"},
        {"role": "assistant", "tool_calls": [{"id": "second", **action}]},
        {"role": "tool", "tool_call_id": "second", "content": "{}"},
    ]}
    bucket, evidence = failures.classify_failure(rec, task, rules)
    assert bucket == FAILURE_BUCKETS[0] and "R1" in evidence


@pytest.mark.parametrize("cost,expected", [(0.07, 0.07), (0.07000001, 0.07), (0.070001, 0.08)])
def test_budget_cap_cent_boundary_has_no_binary_float_overshoot(cost, expected):
    plan = {"sprints": {"N21": {"full_runs": 1}}, "regression_runs": 0, "safety_margin": 0}
    assert manifest.compute_budget_cap(cost, plan) == expected


def test_zero_solved_trials_keep_all_cost_and_time():
    registry, pricing = load_yaml(CONFIG / "models.yaml"), load_yaml(CONFIG / "pricing.yaml")
    rec = {"task_id": "a", "trial": 0, "attempt": 0, "status": "error", "wall_clock_sec": 10,
           "config": {"target_model": "acme-agent-8b-latest", "user_simulator": "usersim-ref-latest"},
           "agent_tokens": {"input": 1_000_000, "cached_input": 0, "output": 0},
           "sim_tokens": {"input": 0, "output": 0}}
    result = metrics.unit_economics([rec], registry, pricing)
    assert result["n_solved"] == 0 and result["n_trials"] == 1
    assert result["full_run_cost_usd"] == pytest.approx(0.6)
    assert result["wall_clock_total_sec"] == 10
    assert result["cost_per_solved_task_usd"] == float("inf")
