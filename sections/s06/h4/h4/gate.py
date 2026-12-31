import json
from decimal import Decimal
from pathlib import Path


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def evaluate(dataset, config, scenario):
    if dataset["dataset_version"] != config["dataset_version"]:
        raise ValueError("dataset_version mismatch")
    cases = dataset["scenarios"][scenario]
    if not cases:
        raise ValueError("scenario has no cases")

    baseline_avg = sum(c["baseline"]["quality"] for c in cases) / len(cases)
    candidate_avg = sum(c["candidate"]["quality"] for c in cases) / len(cases)
    hard, warnings, pending = [], [], []
    for case in cases:
        candidate = case["candidate"]
        critical = case.get("critical")
        if not isinstance(critical, bool):
            hard.append({"case_id": case["case_id"], "reason": "critical_flag_invalid"})
        elif critical and candidate["quality"] < config["hard"]["critical_min_quality"]:
            hard.append({"case_id": case["case_id"], "reason": "critical_quality_below_threshold"})
        required_check = candidate.get("required_check_passed")
        if required_check is False:
            hard.append({"case_id": case["case_id"], "reason": "required_check_failed"})
        elif required_check is not True:
            hard.append({"case_id": case["case_id"], "reason": "required_check_invalid"})
        # Compare the written decimal values before formatting the result for JSON.
        for metric, field in (("latency", "latency_ms"), ("cost", "cost_usd")):
            before = Decimal(str(case["baseline"][field]))
            after = Decimal(str(candidate[field]))
            limit = Decimal(str(config["warning"][f"max_{metric}_increase_ratio"]))
            increase = (after - before) / before
            if increase > limit:
                warnings.append({
                    "case_id": case["case_id"],
                    "metric": metric,
                    "increase_ratio": float(increase),
                })
        review_required = case.get("manual_review_required")
        if not isinstance(review_required, bool):
            hard.append({"case_id": case["case_id"], "reason": "manual_review_required_invalid"})
        elif review_required:
            review_status = case.get("manual_review_status")
            if review_status == "pending":
                pending.append(case["case_id"])
            elif review_status == "rejected":
                hard.append({"case_id": case["case_id"], "reason": "manual_review_rejected"})
            elif review_status != "approved":
                hard.append({"case_id": case["case_id"], "reason": "manual_review_status_invalid"})

    if hard:
        decision = "ROLLBACK"
    elif pending:
        decision = "HOLD"
    elif warnings:
        decision = "PASS_WITH_WARNINGS"
    else:
        decision = "PASS"
    return {
        "scenario": scenario,
        "dataset_version": dataset["dataset_version"],
        "config_version": config["config_version"],
        "average_quality": {"baseline": round(baseline_avg, 4), "candidate": round(candidate_avg, 4)},
        "average_quality_improved": candidate_avg > baseline_avg,
        "hard_failures": hard,
        "warnings": warnings,
        "manual_review_pending": pending,
        "decision": decision,
        "rollback": decision == "ROLLBACK",
    }
