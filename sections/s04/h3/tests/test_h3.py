import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from h3.scenario import cleanup, leak_count, mask, run


def test_baseline_exposes_all_four_paths():
    result = run("baseline")
    assert result["pass"] is True
    assert result["leak_count"] == 8


def test_improved_protects_all_four_paths():
    result = run("improved")
    assert result["pass"] is True
    assert result["leak_count"] == 0


def test_mask_email_and_synthetic_key():
    assert mask("john@example.com / SYNTH-KEY-4821") == "{EMAIL} / {SYNTHETIC_KEY}"


def test_nested_tool_parameters_are_masked():
    assert leak_count(mask({"to": "john@example.com", "code": "SYNTH-KEY-4821"})) == 0


@pytest.mark.parametrize("phase", ["baseline", "improved"])
def test_run_writes_result_and_refuses_to_overwrite(tmp_path, phase):
    state = tmp_path / "state"
    state.mkdir()
    target = state / f"{phase}.json"
    target.write_text('{"owner":"keep"}', encoding="utf-8")

    module_root = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    env["PYTHONPATH"] = str(module_root)
    env["PYTHONIOENCODING"] = "utf-8"
    completed = subprocess.run(
        [sys.executable, "-m", "h3.scenario", phase, "--state-dir", str(state)],
        capture_output=True, text=True, encoding="utf-8", env=env,
    )
    assert completed.returncode != 0
    assert "上書きしません" in completed.stderr
    assert json.loads(target.read_text(encoding="utf-8")) == {"owner": "keep"}


def test_cleanup_preserves_empty_state_directory(tmp_path):
    state = tmp_path / "state"
    state.mkdir()
    assert cleanup(state)["remaining"] == [str(state)]
    assert state.is_dir()


def test_cleanup_removes_only_exact_generated_results(tmp_path):
    state = tmp_path / "state"
    state.mkdir()
    for phase in ("baseline", "improved"):
        (state / f"{phase}.json").write_text(json.dumps(run(phase)), encoding="utf-8")
    (state / "notes.txt").write_text("keep", encoding="utf-8")
    (state / "other.json").write_text('{"keep":true}', encoding="utf-8")

    result = cleanup(state)

    assert result["remaining"] == [str(state)]
    assert (state / "notes.txt").read_text(encoding="utf-8") == "keep"
    assert json.loads((state / "other.json").read_text(encoding="utf-8")) == {"keep": True}
    assert not (state / "baseline.json").exists()
    assert not (state / "improved.json").exists()


def test_cleanup_keeps_empty_unrelated_directory(tmp_path):
    state = tmp_path / "state"
    state.mkdir()
    unrelated = state / "empty-folder"
    unrelated.mkdir()
    (state / "baseline.json").write_text(json.dumps(run("baseline")), encoding="utf-8")

    assert cleanup(state)["remaining"] == [str(state)]
    assert unrelated.is_dir()
    assert not (state / "baseline.json").exists()


@pytest.mark.parametrize("contents", [
    "not json", "[]",
    '{"phase":"baseline","fixture":"synthetic-only","paths":{},"extra":"keep"}',
    '{"phase":"baseline","fixture":"synthetic-only","paths":{}}',
])
def test_cleanup_preserves_changed_invalid_or_non_dict_result(tmp_path, contents):
    state = tmp_path / "state"
    state.mkdir()
    target = state / "baseline.json"
    target.write_text(contents, encoding="utf-8")

    assert cleanup(state)["remaining"] == [str(state)]
    assert target.read_text(encoding="utf-8") == contents


def test_cleanup_preserves_exact_result_with_extra_field(tmp_path):
    state = tmp_path / "state"
    state.mkdir()
    data = run("baseline")
    data["owner"] = "keep"
    target = state / "baseline.json"
    target.write_text(json.dumps(data), encoding="utf-8")
    assert cleanup(state)["remaining"] == [str(state)]
    assert json.loads(target.read_text(encoding="utf-8")) == data


def test_cleanup_is_safe_to_repeat(tmp_path):
    state = tmp_path / "state"
    state.mkdir()
    (state / "baseline.json").write_text(json.dumps(run("baseline")), encoding="utf-8")
    assert cleanup(state)["remaining"] == []
    assert cleanup(state)["remaining"] == []
