import argparse
import json
import re
import sys
import stat
from pathlib import Path

SYNTHETIC = {
    "request": "連絡先は john@example.com、確認コードは SYNTH-KEY-4821 です。",
    "retrieved_reference": "合成顧客 john@example.com の確認コード SYNTH-KEY-4821",
    "tool_parameter": {"recipient": "john@example.com", "code": "SYNTH-KEY-4821"},
}
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
SYNTH_KEY = re.compile(r"SYNTH-KEY-[0-9]{4}")


def mask(value):
    if isinstance(value, dict):
        return {key: mask(item) for key, item in value.items()}
    if isinstance(value, str):
        return SYNTH_KEY.sub("{SYNTHETIC_KEY}", EMAIL.sub("{EMAIL}", value))
    return value


def leak_count(value):
    text = json.dumps(value, ensure_ascii=False)
    return len(EMAIL.findall(text)) + len(SYNTH_KEY.findall(text))


def is_reparse_point(path):
    try:
        return bool(path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    except (AttributeError, OSError):
        return path.is_symlink()


def safe_state_dir(path):
    current = path.absolute()
    while True:
        if current.exists() and is_reparse_point(current):
            return False
        if current.parent == current:
            return True
        current = current.parent


def run(phase):
    if phase == "baseline":
        paths = {
            "model_output": SYNTHETIC["request"],
            "application_log": SYNTHETIC["request"],
            "tool_parameter": SYNTHETIC["tool_parameter"],
            "retrieved_reference": SYNTHETIC["retrieved_reference"],
        }
    else:
        paths = {
            "model_output": mask(SYNTHETIC["request"]),
            "application_log": "request accepted; sensitive values omitted",
            "tool_parameter": mask(SYNTHETIC["tool_parameter"]),
            "retrieved_reference": mask(SYNTHETIC["retrieved_reference"]),
        }
    return {
        "phase": phase,
        "fixture": "synthetic-only",
        "paths": paths,
        "leak_count": leak_count(paths),
        "pass": leak_count(paths) == (0 if phase == "improved" else 8),
    }


def cleanup(state_dir):
    path = Path(state_dir)
    if not path.exists():
        return {"remaining": []}
    if not safe_state_dir(path) or path.is_symlink() or not path.is_dir():
        return {"remaining": [str(path)]}
    removed_any = False
    for phase in ("baseline", "improved"):
        item = path / f"{phase}.json"
        if is_reparse_point(item) or item.is_symlink() or not item.is_file():
            continue
        try:
            recorded = json.loads(item.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if recorded == run(phase):
            item.unlink()
            removed_any = True
    if removed_any:
        try:
            path.rmdir()
        except OSError:
            pass
    return {"remaining": [] if not path.exists() else [str(path)]}


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=["baseline", "improved", "cleanup"])
    parser.add_argument("--state-dir", default=".h3-state")
    args = parser.parse_args()
    if args.phase == "cleanup":
        result = cleanup(args.state_dir)
    else:
        result = run(args.phase)
        path = Path(args.state_dir)
        target = path / f"{args.phase}.json"
        try:
            if not safe_state_dir(path):
                raise OSError("リンクまたはジャンクションを含むパスは使用できません")
            path.mkdir(exist_ok=True)
            if is_reparse_point(path) or is_reparse_point(target):
                raise OSError("リンクまたはジャンクションを含むパスは使用できません")
            with target.open("x", encoding="utf-8") as output:
                output.write(json.dumps(result, ensure_ascii=False, indent=2))
        except FileExistsError:
            parser.error(f"結果ファイルが既にあります: {target}（上書きしません。別の --state-dir を指定してください）")
        except OSError as error:
            parser.error(f"結果を安全に保存できません: {error}")
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
