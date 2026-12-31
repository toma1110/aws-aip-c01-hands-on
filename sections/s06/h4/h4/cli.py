import argparse
import json
import os
import stat
import sys
from pathlib import Path

from .gate import evaluate, load_json

ROOT = Path(__file__).resolve().parents[1]
STATE_ROOT = ROOT / ".h4-state"
REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
RESULT_NAMES = {f"{name}.json" for name in ("baseline", "average-pass-critical-fail", "warning-only", "manual-review", "fixed")}


def resolve_state_dir(raw):
    requested = Path(raw)
    if raw == ".h4-state":
        candidate = STATE_ROOT
    elif requested.is_absolute():
        candidate = requested
    elif requested.parts and requested.parts[0] == ".h4-state":
        candidate = ROOT / requested
    else:
        candidate = STATE_ROOT / requested
    lexical = Path(os.path.abspath(candidate))
    state_root = Path(os.path.abspath(STATE_ROOT))
    if lexical != state_root and state_root not in lexical.parents:
        raise ValueError("output-dir must be inside the dedicated .h4-state directory")
    current = state_root
    relative_parts = lexical.relative_to(state_root).parts
    for part in ((), *[(p,) for p in relative_parts]):
        check = state_root if not part else current / part[0]
        current = check
        try:
            info = check.lstat()
            mode = info.st_mode
            attrs = getattr(info, "st_file_attributes", 0)
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(mode) or attrs & REPARSE_POINT:
            raise ValueError("output-dir symlink or reparse point is not allowed")
    return lexical


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("scenario", choices=["baseline", "average-pass-critical-fail", "warning-only", "manual-review", "fixed", "cleanup"])
    parser.add_argument("--output-dir", default=".h4-state")
    args = parser.parse_args()
    try:
        output_dir = resolve_state_dir(args.output_dir)
    except ValueError as exc:
        parser.error(str(exc))
    if args.scenario == "cleanup":
        try:
            result = cleanup(output_dir)
        except FileNotFoundError:
            print(f"保存先が見つかりません: {output_dir}。実行時の保存先と片付けの記録を確認してください。", file=sys.stderr)
            return 2
    else:
        try:
            result = evaluate(
                load_json(ROOT / "datasets/golden-v1.json"),
                load_json(ROOT / "configs/gate-v1.json"),
                args.scenario,
            )
        except (ValueError, OSError) as exc:
            print(f"評価入力を確認できません: {exc}", file=sys.stderr)
            return 1
        try:
            target = output_dir / f"{args.scenario}.json"
            output_dir.mkdir(parents=True, exist_ok=True)
            with target.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
        except FileExistsError:
            print(f"既存の結果を保護しました: {target}。別の --output-dir を指定してください。", file=sys.stderr)
            return 1
        except OSError as exc:
            print(f"結果を書き込めませんでした: {exc}", file=sys.stderr)
            return 1
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    if result.get("decision") in {"ROLLBACK", "HOLD"}:
        return 2
    return 0


def cleanup(output_dir):
    remaining = []
    try:
        info = output_dir.lstat()
    except FileNotFoundError:
        raise
    except OSError:
        return {"remaining": [str(output_dir)]}
    if (stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400
            or not stat.S_ISDIR(info.st_mode)):
        return {"remaining": [str(output_dir)]}
    try:
        for entry in output_dir.iterdir():
            try:
                info = entry.lstat()
                if (entry.name not in RESULT_NAMES or stat.S_ISLNK(info.st_mode)
                        or getattr(info, "st_file_attributes", 0) & 0x400 or not stat.S_ISREG(info.st_mode)):
                    remaining.append(str(entry))
                    continue
                scenario = entry.stem
                expected = evaluate(load_json(ROOT / "datasets/golden-v1.json"), load_json(ROOT / "configs/gate-v1.json"), scenario)
                expected_bytes = (json.dumps(expected, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
                with entry.open("rb") as stream:
                    actual_bytes = stream.read(len(expected_bytes) * 2 + 1)
                if actual_bytes not in {expected_bytes, expected_bytes.replace(b"\n", b"\r\n")}:
                    remaining.append(str(entry))
                    continue
                entry.unlink()
            except (OSError, ValueError):
                remaining.append(str(entry))
        if not remaining:
            try:
                output_dir.rmdir()
            except OSError:
                remaining.append(str(output_dir))
    except OSError:
        remaining.append(str(output_dir))
    return {"remaining": remaining}


if __name__ == "__main__":
    sys.exit(main())
