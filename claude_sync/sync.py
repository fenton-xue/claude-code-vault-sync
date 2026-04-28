import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from .merge import merge_jsonl_files
from .path_mapping import remap_cwd_in_jsonl, remap_directory_name, detect_path_scenario, set_cwd_in_jsonl
from .storage import (
    backup_project_data,
    copy_session_from_sync,
    copy_session_to_sync,
    encode_project_path,
    get_claude_project_dir,
    get_project_sync_dir,
    get_sessions_dir,
    is_claude_running_for_project,
    list_project_sessions,
    list_sync_sessions,
    read_jsonl,
    read_sync_meta,
    write_jsonl,
    write_sync_meta,
)


def push(project_path: str | Path, dry_run: bool = False) -> dict:
    project_path = str(Path(project_path).resolve())

    if is_claude_running_for_project(project_path):
        return {
            "ok": False,
            "error": "Claude Code 似乎正在该项目中运行，请先退出 Claude Code 再执行 push",
        }

    local_sessions = list_project_sessions(project_path)
    if not local_sessions:
        return {"ok": False, "error": f"在 ~/.claude/projects/ 中未找到该项目的会话数据"}

    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "sessions_count": len(local_sessions),
            "session_ids": [s["session_id"] for s in local_sessions],
        }

    sync_sessions_dir = get_sessions_dir(project_path)
    sync_sessions_dir.mkdir(parents=True, exist_ok=True)

    for session in local_sessions:
        copy_session_to_sync(project_path, session)

    meta = read_sync_meta(project_path)
    meta.setdefault("project_paths", [])

    if project_path not in meta["project_paths"]:
        meta["project_paths"].append(project_path)

    meta["last_push_path"] = project_path
    meta["last_push_time"] = datetime.now(timezone.utc).isoformat()
    write_sync_meta(project_path, meta)

    return {
        "ok": True,
        "sessions_count": len(local_sessions),
        "session_ids": [s["session_id"] for s in local_sessions],
    }


def pull(project_path: str | Path, dry_run: bool = False,
         no_backup: bool = False) -> dict:
    project_path_raw = str(Path(project_path))
    project_path = str(Path(project_path).resolve())

    sync_sessions = list_sync_sessions(project_path)
    if not sync_sessions:
        return {"ok": False, "error": f"在 .claude/claude-sync/sessions/ 中未找到同步数据，请先执行 pull 获取 git 更新"}

    meta = read_sync_meta(project_path)
    recorded_paths = meta.get("project_paths", [])
    source_path, needs_remap = detect_path_scenario(recorded_paths, project_path)

    if dry_run:
        actions = ["remap cwd" if needs_remap else "skip remap",
                   f"merge {len(sync_sessions)} sessions"]
        if not no_backup:
            actions.append("backup existing data")
        return {
            "ok": True,
            "dry_run": True,
            "needs_remap": needs_remap,
            "source_path": source_path,
            "current_path": project_path,
            "sessions_count": len(sync_sessions),
            "actions": actions,
        }

    if not no_backup:
        local_sessions = list_project_sessions(project_path)
        if local_sessions:
            backup_project_data(project_path)

    sync_sessions_dir = get_sessions_dir(project_path)

    # 若设备路径不同，先重映射消息中内嵌的旧路径引用
    if needs_remap and source_path:
        for jsonl_file in sync_sessions_dir.glob("*.jsonl"):
            remap_cwd_in_jsonl(jsonl_file, source_path, project_path_raw)
        for sub_dir in sync_sessions_dir.iterdir():
            if sub_dir.is_dir():
                for jsonl_file in sub_dir.rglob("*.jsonl"):
                    remap_cwd_in_jsonl(jsonl_file, source_path, project_path_raw)

    # 始终恢复被 push 清空的 cwd 为当前设备路径
    for jsonl_file in sync_sessions_dir.glob("*.jsonl"):
        set_cwd_in_jsonl(jsonl_file, project_path)
    for sub_dir in sync_sessions_dir.iterdir():
        if sub_dir.is_dir():
            for jsonl_file in sub_dir.rglob("*.jsonl"):
                set_cwd_in_jsonl(jsonl_file, project_path)

    meta["project_paths"] = recorded_paths + [project_path]
    meta["last_pull_path"] = project_path
    meta["last_pull_time"] = datetime.now(timezone.utc).isoformat()
    write_sync_meta(project_path, meta)

    claude_proj_dir = get_claude_project_dir(project_path)
    claude_proj_dir.mkdir(parents=True, exist_ok=True)

    sync_sessions_dir = get_sessions_dir(project_path)
    merge_jsonl_files(sync_sessions_dir, claude_proj_dir)

    return {
        "ok": True,
        "sessions_count": len(sync_sessions),
        "needs_remap": needs_remap,
        "source_path": source_path,
        "current_path": project_path,
    }


def status(project_path: str | Path) -> dict:
    project_path = str(Path(project_path).resolve())

    local_sessions = list_project_sessions(project_path)
    sync_sessions = list_sync_sessions(project_path)
    meta = read_sync_meta(project_path)

    local_ids = {s["session_id"] for s in local_sessions}
    sync_ids = {s["session_id"] for s in sync_sessions}

    unpushed = local_ids - sync_ids
    unpulled = sync_ids - local_ids

    is_running = is_claude_running_for_project(project_path)

    return {
        "ok": True,
        "local_count": len(local_sessions),
        "sync_count": len(sync_sessions),
        "unpushed": list(unpushed),
        "unpulled": list(unpulled),
        "last_push_time": meta.get("last_push_time"),
        "last_pull_time": meta.get("last_pull_time"),
        "recorded_paths": meta.get("project_paths", []),
        "current_path": project_path,
        "claude_running": is_running,
    }


def init_sync(project_path: str | Path) -> dict:
    project_path = str(Path(project_path).resolve())

    sync_dir = get_project_sync_dir(project_path)
    dirs_to_create = [
        sync_dir / "sessions",
        sync_dir / "backups",
    ]

    created = []
    for d in dirs_to_create:
        if not d.exists():
            d.mkdir(parents=True, exist_ok=True)
            created.append(str(d.relative_to(project_path)))

    meta_path = sync_dir / "sync-meta.json"
    if not meta_path.exists():
        meta = {
            "version": "1",
            "project_paths": [project_path],
        }
        write_sync_meta(project_path, meta)
        created.append(str(meta_path.relative_to(project_path)))

    return {
        "ok": True,
        "sync_dir": str(sync_dir),
        "created": created,
    }
