import json
from pathlib import Path

from .storage import read_jsonl, write_jsonl


def merge_jsonl(source_path: str | Path, dest_path: str | Path) -> None:
    source_lines = read_jsonl(source_path)
    dest_lines = read_jsonl(dest_path)

    if not source_lines:
        return

    indexed: dict[str, tuple[str, float]] = {}

    for line in dest_lines:
        uid, ts = _extract_key(line)
        if uid:
            indexed[uid] = (line, ts)

    for line in source_lines:
        uid, ts = _extract_key(line)
        if uid:
            existing = indexed.get(uid)
            if existing is None or ts > existing[1]:
                indexed[uid] = (line, ts)
        else:
            fallback_key = line.strip()
            indexed.setdefault(fallback_key, (line, 0.0))

    merged = sorted(indexed.values(), key=lambda x: x[1])

    write_jsonl(dest_path, [item[0] for item in merged])


def merge_jsonl_files(source_dir: Path, dest_dir: Path) -> None:
    if not source_dir.exists():
        return

    dest_dir.mkdir(parents=True, exist_ok=True)

    for src_file in source_dir.iterdir():
        if src_file.is_dir():
            dst_sub = dest_dir / src_file.name
            merge_jsonl_files(src_file, dst_sub)
        elif src_file.suffix == ".jsonl":
            dst_file = dest_dir / src_file.name
            if dst_file.exists():
                merge_jsonl(src_file, dst_file)
            else:
                import shutil
                shutil.copy2(src_file, dst_file)
        else:
            dst_file = dest_dir / src_file.name
            if not dst_file.exists():
                import shutil
                shutil.copy2(src_file, dst_file)


def _extract_key(line: str) -> tuple[str, float]:
    uid = ""
    ts = 0.0

    try:
        obj = json.loads(line)
    except (json.JSONDecodeError, TypeError):
        return (uid, ts)

    if isinstance(obj, dict):
        raw_uid = obj.get("uuid", "")
        if raw_uid:
            uid = str(raw_uid)

        raw_ts = obj.get("timestamp", "")
        if raw_ts:
            try:
                from datetime import datetime
                if isinstance(raw_ts, str):
                    parsed = datetime.fromisoformat(raw_ts.replace("Z", "+00:00"))
                    ts = parsed.timestamp()
                elif isinstance(raw_ts, (int, float)):
                    ts = float(raw_ts)
            except (ValueError, TypeError, OSError):
                ts = 0.0

    return (uid, ts)
