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


def run_cli(tmp_path, phase, state_dir):
    env = os.environ.copy()
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])
    return subprocess.run(
        [sys.executable, "-m", "h3.scenario", phase, "--state-dir", str(state_dir)],
        cwd=tmp_path, capture_output=True, text=True, encoding="utf-8", env=env,
    )


@pytest.mark.parametrize("phase", ["baseline", "improved", "cleanup"])
@pytest.mark.parametrize("state_dir", ["", "   "])
def test_reject_blank_state_dir(tmp_path, phase, state_dir):
    result = run_cli(tmp_path, phase, state_dir)
    assert result.returncode == 2
    assert "保存先を指定してください" in result.stderr
    assert not list(tmp_path.iterdir())


def test_cleanup_rejects_wrong_or_repeated_path(tmp_path):
    for phase in ("baseline", "improved"):
        assert run_cli(tmp_path, phase, "trial2").returncode == 0
    wrong = run_cli(tmp_path, "cleanup", "trial22")
    assert wrong.returncode == 2
    assert "保存先が見つかりません" in wrong.stderr
    assert not wrong.stdout
    done = run_cli(tmp_path, "cleanup", "trial2")
    assert done.returncode == 0
    assert json.loads(done.stdout) == {
        "state_dir": "trial2", "removed": ["baseline.json", "improved.json"], "remaining": [],
    }
    assert not (tmp_path / "trial2").exists()
    assert run_cli(tmp_path, "cleanup", "trial2").returncode == 2


@pytest.mark.parametrize("edit", ["number", "duplicate"])
def test_cleanup_reports_files_preserved_after_edit(tmp_path, edit):
    state = tmp_path / "trial"
    state.mkdir()
    (state / "baseline.json").write_text(json.dumps(run("baseline")), encoding="utf-8")
    data = json.dumps(run("improved"))
    if edit == "number":
        data = data.replace('"pass": true', '"pass": 1')
    else:
        data = '{"phase": "edited", ' + data[1:]
    target = state / "improved.json"
    target.write_text(data, encoding="utf-8")
    result = run_cli(tmp_path, "cleanup", "trial")
    assert result.returncode == 1
    assert json.loads(result.stdout) == {
        "state_dir": "trial", "removed": ["baseline.json"], "remaining": ["trial"],
    }
    assert target.read_text(encoding="utf-8") == data
