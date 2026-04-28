import json
from pathlib import Path

from .storage import (
    encode_project_path,
    get_claude_data_dir,
    read_jsonl,
    write_jsonl,
)


def set_cwd_in_jsonl(file_path: str | Path, project_path: str) -> None:
    """为 cwd 为空的记录填入当前项目路径（pull 时恢复设备路径）。"""
    lines = read_jsonl(file_path)
    new_lines = []
    project_str = str(Path(project_path).resolve())

    for line in lines:
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            new_lines.append(line)
            continue

        cwd = obj.get("cwd", "")
        if not cwd:
            obj["cwd"] = project_str

        new_lines.append(json.dumps(obj, ensure_ascii=False))

    write_jsonl(file_path, new_lines)


def _normalize(p: str | Path) -> str:
    return str(Path(p).resolve())


def remap_cwd_in_jsonl(file_path: str | Path, old_project_path: str,
                       new_project_path: str) -> None:
    old_norm = _normalize(old_project_path)
    new_norm = _normalize(new_project_path)
    old_raw = str(Path(old_project_path))
    new_raw = str(Path(new_project_path))

    lines = read_jsonl(file_path)
    new_lines = []
    for line in lines:
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            new_lines.append(line)
            continue

        changed = False

        if "cwd" in obj:
            cwd = obj["cwd"]
            cwd_norm = _normalize(cwd)

            if cwd_norm.startswith(old_norm):
                suffix = cwd_norm[len(old_norm):]
                obj["cwd"] = new_raw + suffix
                changed = True
            elif old_norm.startswith(cwd_norm):
                obj["cwd"] = new_raw
                changed = True

        if "message" in obj and isinstance(obj["message"], dict):
            content = obj["message"].get("content")
            if isinstance(content, str) and old_raw in content:
                obj["message"]["content"] = content.replace(old_raw, new_raw)
                changed = True
            elif isinstance(content, list):
                for block in content:
                    if isinstance(block, dict):
                        for key in ("text", "thinking", "input"):
                            val = block.get(key)
                            if isinstance(val, str) and old_raw in val:
                                block[key] = val.replace(old_raw, new_raw)
                                changed = True

        if changed:
            new_lines.append(json.dumps(obj, ensure_ascii=False))
        else:
            new_lines.append(line)

    write_jsonl(file_path, new_lines)


def remap_directory_name(old_project_path: str, new_project_path: str) -> None:
    old_encoded = encode_project_path(old_project_path)
    new_encoded = encode_project_path(new_project_path)

    if old_encoded == new_encoded:
        return

    projects_dir = get_claude_data_dir() / "projects"
    old_dir = projects_dir / old_encoded
    new_dir = projects_dir / new_encoded

    if not old_dir.exists():
        return

    if new_dir.exists():
        _merge_directories(old_dir, new_dir)
    else:
        old_dir.rename(new_dir)


def _merge_directories(src_dir: Path, dst_dir: Path) -> None:
    import shutil
    for item in src_dir.iterdir():
        dst_item = dst_dir / item.name
        if item.is_dir():
            if dst_item.exists():
                for sub in item.iterdir():
                    dst_sub = dst_item / sub.name
                    if not dst_sub.exists():
                        shutil.copy2(sub, dst_sub)
            else:
                shutil.copytree(item, dst_item)
        else:
            if not dst_item.exists():
                shutil.copy2(item, dst_item)


def detect_path_scenario(sync_meta_paths: list[str],
                         current_path: str) -> tuple[str | None, bool]:
    current = str(Path(current_path).resolve())

    if not sync_meta_paths:
        return None, False

    for p in sync_meta_paths:
        if not p:
            continue
        try:
            resolved = str(Path(p).expanduser().resolve())
        except (OSError, RuntimeError):
            resolved = p
        if resolved == current:
            return current, False

    source = sync_meta_paths[-1]
    return (source, True) if source else (None, False)
