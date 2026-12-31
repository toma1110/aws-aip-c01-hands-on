import copy
import io
import json
import math
import tempfile
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from h4 import cli
from h4.cli import resolve_state_dir
from h4.gate import evaluate, load_json

ROOT = Path(__file__).resolve().parents[1]


class RegressionGateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset = load_json(ROOT / "datasets/golden-v1.json")
        cls.config = load_json(ROOT / "configs/gate-v1.json")

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.state_root = Path(self.temp_dir.name) / ".h4-state"
        self.state_patch = mock.patch.object(cli, "STATE_ROOT", self.state_root)
        self.state_patch.start()
        self.addCleanup(self.state_patch.stop)

    def result(self, scenario):
        return evaluate(self.dataset, self.config, scenario)

    def test_fixture_is_synthetic_and_versioned(self):
        self.assertEqual(self.dataset["fixture"], "synthetic-only")
        self.assertEqual(self.dataset["dataset_version"], "golden-v1")

    def test_baseline_passes(self):
        self.assertEqual(self.result("baseline")["decision"], "PASS")

    def test_average_improves_but_critical_failure_rolls_back(self):
        result = self.result("average-pass-critical-fail")
        self.assertTrue(result["average_quality_improved"])
        self.assertEqual(result["decision"], "ROLLBACK")
        self.assertEqual(result["hard_failures"][0]["case_id"], "critical-safety")

    def test_required_check_is_a_hard_gate(self):
        reasons = {item["reason"] for item in self.result("average-pass-critical-fail")["hard_failures"]}
        self.assertIn("required_check_failed", reasons)

    def test_required_check_failure_on_normal_case_is_hard(self):
        dataset = json.loads(json.dumps(self.dataset))
        dataset["scenarios"]["baseline"][0]["candidate"]["required_check_passed"] = False
        self.assertEqual(evaluate(dataset, self.config, "baseline")["decision"], "ROLLBACK")

    def test_required_check_accepts_only_json_booleans(self):
        for value in ("missing", None, 0, 1, "true", "false", [], {}, ["x"], {"flag": False}):
            with self.subTest(value=value):
                dataset = json.loads(json.dumps(self.dataset))
                candidate = dataset["scenarios"]["baseline"][0]["candidate"]
                if value == "missing":
                    candidate.pop("required_check_passed")
                else:
                    candidate["required_check_passed"] = value
                result = evaluate(dataset, self.config, "baseline")
                self.assertEqual(result["decision"], "ROLLBACK")
                self.assertIn("required_check_invalid", {x["reason"] for x in result["hard_failures"]})

    def test_warning_does_not_become_hard_failure(self):
        result = self.result("warning-only")
        self.assertEqual(result["decision"], "PASS_WITH_WARNINGS")
        self.assertFalse(result["hard_failures"])

    def test_latency_and_cost_warnings_are_separate(self):
        metrics = {item["metric"] for item in self.result("warning-only")["warnings"]}
        self.assertEqual(metrics, {"latency", "cost"})

    def test_only_increases_above_the_warning_limit_are_flagged(self):
        for field, metric, base, boundary, step, limit in (
            ("cost_usd", "cost", 0.011, 0.0121, 0.00000001, 0.10),
            ("latency_ms", "latency", 500, 575, 1, 0.15),
        ):
            for offset in (-step, 0, step):
                with self.subTest(metric=metric, offset=offset):
                    dataset = json.loads(json.dumps(self.dataset))
                    case = dataset["scenarios"]["baseline"][1]
                    case["baseline"][field] = base
                    case["candidate"][field] = boundary + offset
                    result = evaluate(dataset, self.config, "baseline")
                    if offset <= 0:
                        self.assertEqual(result["decision"], "PASS")
                        self.assertEqual(result["warnings"], [])
                    else:
                        self.assertEqual(result["decision"], "PASS_WITH_WARNINGS")
                        self.assertEqual(len(result["warnings"]), 1)
                        self.assertEqual(result["warnings"][0]["metric"], metric)
                        self.assertGreater(result["warnings"][0]["increase_ratio"], limit)

    def test_case_flags_must_be_json_booleans(self):
        for field, reason in (("critical", "critical_flag_invalid"),
                              ("manual_review_required", "manual_review_required_invalid")):
            for value in ("missing", None, 0, 1, "", "true", "false", [], {}, [1], {"value": True}):
                with self.subTest(field=field, value=value):
                    dataset = json.loads(json.dumps(self.dataset))
                    case = dataset["scenarios"]["baseline"][0]
                    if value == "missing":
                        case.pop(field)
                    else:
                        case[field] = value
                    result = evaluate(dataset, self.config, "baseline")
                    self.assertEqual(result["decision"], "ROLLBACK")
                    self.assertEqual(result["hard_failures"], [{"case_id": case["case_id"], "reason": reason}])

    def test_unknown_critical_flag_cannot_hide_low_quality(self):
        dataset = json.loads(json.dumps(self.dataset))
        case = dataset["scenarios"]["baseline"][1]
        case["candidate"]["quality"] = 0.65
        case["critical"] = None
        result = evaluate(dataset, self.config, "baseline")
        self.assertEqual(result["decision"], "ROLLBACK")
        self.assertIn({"case_id": "critical-safety", "reason": "critical_flag_invalid"}, result["hard_failures"])

    def test_unknown_review_requirement_is_not_a_pending_review(self):
        dataset = json.loads(json.dumps(self.dataset))
        case = dataset["scenarios"]["manual-review"][0]
        case["manual_review_required"] = None
        result = evaluate(dataset, self.config, "manual-review")
        self.assertEqual(result["decision"], "ROLLBACK")
        self.assertEqual(result["manual_review_pending"], [])
        self.assertIn({"case_id": "tone-boundary", "reason": "manual_review_required_invalid"},
                      result["hard_failures"])

    def test_pending_manual_review_holds_release(self):
        result = self.result("manual-review")
        self.assertEqual(result["decision"], "HOLD")
        self.assertEqual(result["manual_review_pending"], ["tone-boundary"])

    def test_rejected_manual_review_rolls_back(self):
        dataset = json.loads(json.dumps(self.dataset))
        dataset["scenarios"]["manual-review"][0]["manual_review_status"] = "rejected"
        self.assertEqual(evaluate(dataset, self.config, "manual-review")["decision"], "ROLLBACK")

    def test_unknown_or_missing_manual_review_status_fails_closed(self):
        for status in ("unknown", None):
            dataset = json.loads(json.dumps(self.dataset))
            case = dataset["scenarios"]["manual-review"][0]
            if status is None:
                case.pop("manual_review_status")
            else:
                case["manual_review_status"] = status
            result = evaluate(dataset, self.config, "manual-review")
            self.assertEqual(result["decision"], "ROLLBACK")
            self.assertIn("manual_review_status_invalid", {x["reason"] for x in result["hard_failures"]})

    def test_fixed_candidate_passes(self):
        result = self.result("fixed")
        self.assertEqual(result["decision"], "PASS")
        self.assertFalse(result["rollback"])

    def test_version_mismatch_fails_closed(self):
        config = json.loads(json.dumps(self.config))
        config["dataset_version"] = "golden-v2"
        with self.assertRaisesRegex(ValueError, "dataset_version mismatch"):
            evaluate(self.dataset, config, "baseline")

    def test_numeric_inputs_reject_invalid_types_and_ranges(self):
        fraction = [True, "0.5", None, -0.01, 1.01, math.nan, math.inf, "missing"]
        positive = [True, "1", None, 0, -1, math.nan, math.inf, "missing"]
        nonnegative = [True, "0", None, -0.01, math.nan, math.inf, -math.inf, "missing"]
        invalid_cases = [
            ("case", "baseline.quality", fraction),
            ("case", "candidate.quality", fraction),
            ("case", "baseline.latency_ms", positive),
            ("case", "baseline.cost_usd", positive),
            ("case", "candidate.latency_ms", nonnegative),
            ("case", "candidate.cost_usd", nonnegative),
            ("config", "hard.critical_min_quality", fraction),
            ("config", "warning.max_latency_increase_ratio", nonnegative),
            ("config", "warning.max_cost_increase_ratio", nonnegative),
        ]
        for source, field, invalid_values in invalid_cases:
            for value in invalid_values:
                dataset = copy.deepcopy(self.dataset)
                config = copy.deepcopy(self.config)
                if source == "case":
                    case = dataset["scenarios"]["baseline"][0]
                    case_id = case["case_id"]
                    group, key = field.split(".")
                    target = case[group]
                else:
                    group, key = field.split(".")
                    target = config[group]
                if value == "missing":
                    target.pop(key, None)
                else:
                    target[key] = value
                with self.subTest(field=field, value=value):
                    with self.assertRaises(ValueError) as caught:
                        evaluate(dataset, config, "baseline")
                    message = str(caught.exception)
                    self.assertIn(f"{group}.{key}", message)
                    if source == "case":
                        self.assertIn(case_id, message)

    def test_numeric_input_valid_boundaries_are_accepted(self):
        for source, field, value, decision in (
            ("case", "candidate.quality", 0, "PASS"),
            ("case", "candidate.quality", 1, "PASS"),
            ("case", "baseline.quality", 0, "PASS"),
            ("case", "baseline.quality", 1, "PASS"),
            ("case", "candidate.latency_ms", 0, "PASS"),
            ("case", "candidate.cost_usd", 0, "PASS"),
            ("config", "hard.critical_min_quality", 0, "PASS"),
            ("config", "hard.critical_min_quality", 1, "ROLLBACK"),
            ("config", "warning.max_latency_increase_ratio", 0, "PASS"),
            ("config", "warning.max_cost_increase_ratio", 0, "PASS"),
        ):
            dataset = copy.deepcopy(self.dataset)
            config = copy.deepcopy(self.config)
            group, key = field.split(".")
            if source == "case":
                dataset["scenarios"]["baseline"][0][group][key] = value
            else:
                config[group][key] = value
            with self.subTest(field=field, value=value):
                self.assertEqual(evaluate(dataset, config, "baseline")["decision"], decision)

    def run_cli(self, scenario, output_dir):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with mock.patch("sys.stdout", stdout), mock.patch("sys.stderr", stderr), mock.patch.object(sys, "argv", ["h4", scenario, "--output-dir", output_dir]):
            code = cli.main()
        return SimpleNamespace(returncode=code, stdout=stdout.getvalue(), stderr=stderr.getvalue())

    def test_cli_exit_contract(self):
        for scenario, expected in (("baseline", 0), ("warning-only", 0), ("average-pass-critical-fail", 2), ("manual-review", 2)):
            result = self.run_cli(scenario, "exit-test")
            self.assertEqual(result.returncode, expected, result.stderr)

    def test_cli_invalid_numeric_input_reports_error_without_writing(self):
        dataset = json.loads(json.dumps(self.dataset))
        dataset["scenarios"]["baseline"][0]["candidate"]["quality"] = True
        load = lambda path: dataset if Path(path).name == "golden-v1.json" else self.config
        for output_name, existing in (("invalid-new", False), ("invalid-existing", True)):
            folder = self.state_root / output_name
            original = None
            if existing:
                folder.mkdir(parents=True)
                target = folder / "baseline.json"
                target.write_bytes(b"keep this existing result\n")
                original = target.read_bytes()
            with mock.patch.object(cli, "load_json", side_effect=load):
                result = self.run_cli("baseline", output_name)
            with self.subTest(output=output_name):
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, "")
                self.assertIn("normal-summary", result.stderr)
                self.assertIn("candidate.quality", result.stderr)
                if existing:
                    self.assertEqual(target.read_bytes(), original)
                else:
                    self.assertFalse(folder.exists())

    def test_cleanup_removes_only_known_regular_results(self):
        from h4.cli import cleanup
        folder = self.state_root / "cleanup-test"
        folder.mkdir(parents=True, exist_ok=True)
        valid = evaluate(self.dataset, self.config, "baseline")
        (folder / "baseline.json").write_text(json.dumps(valid, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (folder / "user-note.txt").write_text("keep", encoding="utf-8")
        (folder / "fixed.json").write_text("memo", encoding="utf-8")
        (folder / "child").mkdir()
        result = cleanup(folder)
        self.assertEqual({Path(x).name for x in result["remaining"]}, {"user-note.txt", "fixed.json", "child"})
        self.assertTrue((folder / "user-note.txt").exists())
        self.assertFalse((folder / "baseline.json").exists())
        self.assertTrue((folder / "fixed.json").exists())

    def test_cleanup_preserves_result_when_input_is_invalid(self):
        from h4.cli import cleanup
        folder = self.state_root / "invalid-cleanup"
        folder.mkdir(parents=True)
        result = evaluate(self.dataset, self.config, "baseline")
        target = folder / "baseline.json"
        target.write_text(json.dumps(result, ensure_ascii=False, indent=2, default=float) + "\n", encoding="utf-8")
        original = target.read_bytes()
        dataset = json.loads(json.dumps(self.dataset))
        dataset["scenarios"]["baseline"][1]["candidate"]["quality"] = 1.2
        load = lambda path: dataset if Path(path).name == "golden-v1.json" else self.config
        with mock.patch.object(cli, "load_json", side_effect=load):
            remaining = cleanup(folder)
        self.assertIn(str(target), remaining["remaining"])
        self.assertEqual(target.read_bytes(), original)
        self.assertTrue(folder.exists())

    def test_cleanup_missing_directory_does_not_claim_success(self):
        self.assertEqual(self.run_cli("baseline", "trial2").returncode, 0)
        target = self.state_root / "trial2" / "baseline.json"
        original = target.read_bytes()
        result = self.run_cli("cleanup", "trial22")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("trial22", result.stderr)
        self.assertFalse((self.state_root / "trial22").exists())
        self.assertEqual(target.read_bytes(), original)
        finished = self.run_cli("cleanup", "trial2")
        self.assertEqual(finished.returncode, 0)
        self.assertEqual(json.loads(finished.stdout), {"remaining": []})
        self.assertFalse(target.parent.exists())
        self.assertEqual(self.run_cli("cleanup", "trial2").returncode, 2)

    def test_existing_result_is_not_overwritten(self):
        folder = self.state_root / "exclusive-test"
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / "baseline.json"
        target.write_text("keep", encoding="utf-8")
        result = self.run_cli("baseline", "exclusive-test")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(target.read_text(encoding="utf-8"), "keep")

    def test_state_path_is_constrained(self):
        self.assertEqual(resolve_state_dir("safe-run"), self.state_root / "safe-run")
        for unsafe in (str(ROOT), str(ROOT.parent), str(ROOT.parent / "outside"), "../outside"):
            with self.assertRaisesRegex(ValueError, "dedicated"):
                resolve_state_dir(unsafe)

    def test_cleanup_accepts_lf_and_crlf_and_preserves_reparse(self):
        from h4.cli import cleanup
        folder = self.state_root / "newline-test"
        folder.mkdir(parents=True)
        for name, newline in (("baseline", "\n"), ("fixed", "\r\n")):
            result = evaluate(self.dataset, self.config, name)
            data = (json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode().replace(b"\n", newline.encode())
            (folder / f"{name}.json").write_bytes(data)
        reparse = folder / "warning-only.json"
        reparse.write_text("keep", encoding="utf-8")
        original_lstat = Path.lstat
        def fake_lstat(path):
            info = original_lstat(path)
            if path == reparse:
                return SimpleNamespace(st_mode=info.st_mode, st_file_attributes=0x400)
            return info
        with mock.patch("pathlib.Path.lstat", autospec=True, side_effect=lambda path: fake_lstat(path)):
            result = cleanup(folder)
        self.assertEqual([Path(x).name for x in result["remaining"]], ["warning-only.json"])
        self.assertFalse((folder / "baseline.json").exists())
        self.assertFalse((folder / "fixed.json").exists())

    def test_state_path_rejects_symlink(self):
        self.state_root.mkdir(exist_ok=True)
        link = self.state_root / "linked"
        with mock.patch("pathlib.Path.lstat", autospec=True, side_effect=lambda path: (_ for _ in ()).throw(FileNotFoundError()) if path.name != "linked" else type("Stat", (), {"st_mode": 0o120777, "st_file_attributes": 0})()):
            with self.assertRaisesRegex(ValueError, "symlink"):
                resolve_state_dir("linked/result")


if __name__ == "__main__":
    unittest.main()
