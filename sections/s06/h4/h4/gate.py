import json
import math
from decimal import Decimal
from fractions import Fraction
from pathlib import Path


def load_json(path):
    source = Path(path)

    # Check before building a dict, which would keep only the last value.
    def unique_fields(pairs):
        fields = {}
        for name, value in pairs:
            if name in fields:
                raise ValueError(f"{source.name} で項目名 {name!r} が重複しています。入力元を確認してください。")
            fields[name] = value
        return fields

    return json.loads(source.read_text(encoding="utf-8"), object_pairs_hook=unique_fields)


def _check_number(value, path, *, unit_interval=False, positive=False):
    # Python treats booleans as integers, but a flag is not a score or a measurement.
    if type(value) not in (int, float) or (type(value) is float and not math.isfinite(value)):
        raise ValueError(f"{path} は有限な数値で指定してください。")
    if unit_interval and not 0 <= value <= 1:
        raise ValueError(f"{path} は0以上1以下の数値で指定してください。")
    if positive and value <= 0:
        raise ValueError(f"{path} は0より大きい数値で指定してください。")
    if value < 0:
        raise ValueError(f"{path} は0以上の数値で指定してください。")


def _mapping(value, path):
    if not isinstance(value, dict):
        raise ValueError(f"{path} はオブジェクトで指定してください。")
    return value


def _identifier(mapping, key, path):
    if key not in mapping:
        raise ValueError(f"{path} がありません。評価対象を特定できません。")
    value = mapping[key]
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{path} は空でない文字列で指定してください。対象を特定できないため評価できません。")
    if value != value.strip():
        raise ValueError(f"{path} の前後に空白があります。識別子を正確に確認してください。")
    return value


def _validate_inputs(dataset, config, scenario):
    _mapping(dataset, "dataset")
    _mapping(config, "config")
    dataset_version = _identifier(dataset, "dataset_version", "dataset.dataset_version")
    config_dataset_version = _identifier(config, "dataset_version", "config.dataset_version")
    _identifier(config, "config_version", "config.config_version")
    if dataset_version != config_dataset_version:
        raise ValueError(
            "dataset_version mismatch: dataset.dataset_version と config.dataset_version のバージョンが一致しません。"
        )
    scenarios = _mapping(dataset.get("scenarios"), "dataset.scenarios")
    if scenario not in scenarios:
        raise ValueError(f"dataset.scenarios.{scenario} が見つかりません。")
    cases = scenarios[scenario]
    if not isinstance(cases, list) or not cases:
        raise ValueError(f"dataset.scenarios.{scenario} に評価対象のケースがありません。")

    hard_config = _mapping(config.get("hard"), "config.hard")
    warning_config = _mapping(config.get("warning"), "config.warning")
    _check_number(hard_config.get("critical_min_quality"), "config.hard.critical_min_quality", unit_interval=True)
    for key in ("max_latency_increase_ratio", "max_cost_increase_ratio"):
        _check_number(warning_config.get(key), f"config.warning.{key}")

    seen_case_ids = set()
    for index, raw_case in enumerate(cases, start=1):
        case = _mapping(raw_case, f"case #{index}")
        case_id = _identifier(case, "case_id", f"dataset.scenarios.{scenario}[{index - 1}].case_id")
        if case_id in seen_case_ids:
            raise ValueError(
                f"dataset.scenarios.{scenario}[{index - 1}].case_id が重複しています（{case_id}）。"
                "同じケースを二重に集計しないよう、ケースIDを確認してください。"
            )
        seen_case_ids.add(case_id)
        for side in ("baseline", "candidate"):
            path = f"{case_id}.{side}"
            values = _mapping(case.get(side), path)
            _check_number(values.get("quality"), f"{path}.quality", unit_interval=True)
            for field in ("latency_ms", "cost_usd"):
                _check_number(values.get(field), f"{path}.{field}", positive=(side == "baseline"))
    return cases


def _mean_quality(cases, side):
    # Compare the decimal scores exactly. Round only the values shown in the report.
    return sum(Fraction(str(case[side]["quality"])) for case in cases) / len(cases)


def evaluate(dataset, config, scenario):
    cases = _validate_inputs(dataset, config, scenario)
    baseline_avg = _mean_quality(cases, "baseline")
    candidate_avg = _mean_quality(cases, "candidate")

    hard, warnings, pending = [], [], []
    for case in cases:
        case_id = case["case_id"]
        candidate = case["candidate"]
        critical = case.get("critical")
        if not isinstance(critical, bool):
            hard.append({"case_id": case_id, "reason": "critical_flag_invalid"})
        elif critical and candidate["quality"] < config["hard"]["critical_min_quality"]:
            hard.append({"case_id": case_id, "reason": "critical_quality_below_threshold"})
        required_check = candidate.get("required_check_passed")
        if required_check is False:
            hard.append({"case_id": case_id, "reason": "required_check_failed"})
        elif required_check is not True:
            hard.append({"case_id": case_id, "reason": "required_check_invalid"})
        # Use decimal values made from the JSON numbers for exact threshold comparisons.
        for metric, field in (("latency", "latency_ms"), ("cost", "cost_usd")):
            before = Decimal(str(case["baseline"][field]))
            after = Decimal(str(candidate[field]))
            limit = Decimal(str(config["warning"][f"max_{metric}_increase_ratio"]))
            increase = (after - before) / before
            if increase > limit:
                ratio = float(increase)
                if not math.isfinite(ratio):
                    raise ValueError(
                        f"{case_id}.candidate.{field} は増加率を有限の値で表せる範囲にしてください。"
                    )
                warnings.append({
                    "case_id": case_id,
                    "metric": metric,
                    "increase_ratio": ratio,
                })
        review_required = case.get("manual_review_required")
        if not isinstance(review_required, bool):
            hard.append({"case_id": case_id, "reason": "manual_review_required_invalid"})
        elif review_required:
            review_status = case.get("manual_review_status")
            if review_status == "pending":
                pending.append(case_id)
            elif review_status == "rejected":
                hard.append({"case_id": case_id, "reason": "manual_review_rejected"})
            elif review_status != "approved":
                hard.append({"case_id": case_id, "reason": "manual_review_status_invalid"})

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
        "average_quality": {
            "baseline": float(round(baseline_avg, 4)),
            "candidate": float(round(candidate_avg, 4)),
        },
        "average_quality_improved": candidate_avg > baseline_avg,
        "hard_failures": hard,
        "warnings": warnings,
        "manual_review_pending": pending,
        "decision": decision,
        "rollback": decision == "ROLLBACK",
    }
