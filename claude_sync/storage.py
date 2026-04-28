import json
import os
import shutil
from pathlib import Path
from typing import Optional


def get_claude_data_dir() -> Path:
    override = os.environ.get("CLAUDE_DATA_DIR")
    if override:
        return Path(override)
    return Path.home() / ".claude"


def get_project_sync_dir(project_path: str | Path) -> Path:
    return Path(project_path) / ".claude" / "claude-sync"


def get_sessions_dir(project_path: str | Path) -> Path:
    return get_project_sync_dir(project_path) / "sessions"


def get_backups_dir(project_path: str | Path) -> Path:
    return get_project_sync_dir(project_path) / "backups"


def get_sync_meta_path(project_path: str | Path) -> Path:
    return get_project_sync_dir(project_path) / "sync-meta.json"


def encode_project_path(project_path: str | Path) -> str:
    path_str = str(Path(project_path).resolve())

    # Windows path with drive letter (e.g., D:\Workspace\...)
    # Encode as: D--Workspace-... (colon->dash, backslash->dash, no leading dash)
    if len(path_str) >= 2 and path_str[1] == ":":
        return path_str.replace(":", "-").replace("\\", "-")

    result = path_str.replace("/", "-")
    if not result.startswith("-"):
        result = "-" + result
    return result


def get_claude_project_dir(project_path: str | Path) -> Path:
    return get_claude_data_dir() / "projects" / encode_project_path(project_path)


def list_project_sessions(project_path: str | Path) -> list[dict]:
    claude_proj_dir = get_claude_project_dir(project_path)
    if not claude_proj_dir.exists():
        return []

    sessions = []
    for entry in claude_proj_dir.iterdir():
        if entry.is_dir():
            session_id = entry.name
            session_data = {"session_id": session_id, "jsonl_files": [], "subagents": []}
            for f in entry.glob("*.jsonl"):
                session_data["jsonl_files"].append(str(f))
            subagents_dir = entry / "subagents"
            if subagents_dir.exists():
                for sf in subagents_dir.iterdir():
                    session_data["subagents"].append(str(sf))
            if session_data["jsonl_files"]:
                sessions.append(session_data)
        elif entry.suffix == ".jsonl":
            session_id = entry.stem
            session_data = {"session_id": session_id, "jsonl_files": [str(entry)], "subagents": []}
            subagents_dir = claude_proj_dir / session_id / "subagents"
            if subagents_dir.exists():
                for sf in subagents_dir.iterdir():
                    session_data["subagents"].append(str(sf))
            sessions.append(session_data)

    return sessions


def read_jsonl(path: str | Path) -> list[str]:
    p = Path(path)
    if not p.exists():
        return []
    with open(p, "r", encoding="utf-8") as f:
        return [line.rstrip("\n") for line in f if line.strip()]


def write_jsonl(path: str | Path, lines: list[str]) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        for line in lines:
            f.write(line + "\n")


def read_jsonl_objects(path: str | Path) -> list[dict]:
    lines = read_jsonl(path)
    objects = []
    for line in lines:
        try:
            objects.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    return objects


def write_jsonl_objects(path: str | Path, objects: list[dict]) -> None:
    lines = [json.dumps(obj, ensure_ascii=False) for obj in objects]
    write_jsonl(path, lines)


def read_sync_meta(project_path: str | Path) -> dict:
    meta_path = get_sync_meta_path(project_path)
    if not meta_path.exists():
        return {"version": "1", "project_paths": []}
    with open(meta_path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_sync_meta(project_path: str | Path, meta: dict) -> None:
    meta_path = get_sync_meta_path(project_path)
    meta_path.parent.mkdir(parents=True, exist_ok=True)
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2, ensure_ascii=False)


def strip_cwd_in_jsonl(file_path: str | Path) -> None:
    """清空 JSONL 文件中每条记录的 cwd 字段，避免设备路径泄漏到 sync 目录。"""
    lines = read_jsonl(file_path)
    new_lines = []
    for line in lines:
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            new_lines.append(line)
            continue
        if "cwd" in obj:
            obj["cwd"] = ""
        new_lines.append(json.dumps(obj, ensure_ascii=False))
    write_jsonl(file_path, new_lines)


def copy_session_to_sync(project_path: str | Path, session_data: dict) -> None:
    sync_sessions_dir = get_sessions_dir(project_path)
    sync_sessions_dir.mkdir(parents=True, exist_ok=True)

    session_id = session_data["session_id"]

    for jsonl_file in session_data["jsonl_files"]:
        src = Path(jsonl_file)
        dst = sync_sessions_dir / src.name
        shutil.copy2(src, dst)
        strip_cwd_in_jsonl(dst)

    if session_data["subagents"]:
        subagents_dst = sync_sessions_dir / session_id / "subagents"
        subagents_dst.mkdir(parents=True, exist_ok=True)
        for sub_file in session_data["subagents"]:
            src = Path(sub_file)
            dst = subagents_dst / src.name
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            if dst.suffix == ".jsonl":
                strip_cwd_in_jsonl(dst)


def copy_session_from_sync(project_path: str | Path, session_id: str,
                           claude_project_dir: Path) -> None:
    sync_sessions_dir = get_sessions_dir(project_path)

    claude_project_dir.mkdir(parents=True, exist_ok=True)

    for src in sync_sessions_dir.glob(f"{session_id}.jsonl"):
        dst = claude_project_dir / src.name
        shutil.copy2(src, dst)

    sync_subagents_dir = sync_sessions_dir / session_id / "subagents"
    if sync_subagents_dir.exists():
        claude_subagents_dir = claude_project_dir / session_id / "subagents"
        claude_subagents_dir.mkdir(parents=True, exist_ok=True)
        for src in sync_subagents_dir.iterdir():
            if src.is_file():
                dst = claude_subagents_dir / src.name
                shutil.copy2(src, dst)


def backup_project_data(project_path: str | Path) -> Optional[Path]:
    claude_proj_dir = get_claude_project_dir(project_path)
    if not claude_proj_dir.exists():
        return None

    backups_dir = get_backups_dir(project_path)
    backups_dir.mkdir(parents=True, exist_ok=True)

    from datetime import datetime
    import platform
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    hostname = platform.node().split(".")[0]
    backup_name = f"{ts}-{hostname}"
    backup_path = backups_dir / backup_name

    shutil.copytree(claude_proj_dir, backup_path, dirs_exist_ok=True)
    return backup_path


def list_sync_sessions(project_path: str | Path) -> list[dict]:
    sync_sessions_dir = get_sessions_dir(project_path)
    if not sync_sessions_dir.exists():
        return []

    sessions = []
    seen = set()
    for entry in sync_sessions_dir.iterdir():
        if entry.is_dir():
            sid = entry.name
            if sid not in seen:
                sessions.append({"session_id": sid, "jsonl_files": [],
                                 "subagents": []})
                seen.add(sid)
        elif entry.suffix == ".jsonl":
            sid = entry.stem
            if sid not in seen:
                session = {"session_id": sid, "jsonl_files": [str(entry)],
                           "subagents": []}
                subagents_dir = sync_sessions_dir / sid / "subagents"
                if subagents_dir.exists():
                    for sf in subagents_dir.iterdir():
                        session["subagents"].append(str(sf))
                sessions.append(session)
                seen.add(sid)

    return sessions


def is_claude_running_for_project(project_path: str | Path) -> bool:
    encoded = encode_project_path(project_path)
    project_path_str = str(Path(project_path).resolve())

    sessions_dir = get_claude_data_dir() / "sessions"
    if not sessions_dir.exists():
        return False

    for session_file in sessions_dir.glob("*.json"):
        try:
            data = json.loads(session_file.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue

        session_cwd = data.get("cwd", "")
        if session_cwd and Path(session_cwd).resolve() == Path(project_path_str):
            return True

    return False
