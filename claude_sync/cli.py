import argparse
import sys
from pathlib import Path


def _resolve_project(project: str | None) -> str:
    if project:
        return str(Path(project).resolve())
    return str(Path.cwd())


def cmd_push(args: argparse.Namespace) -> None:
    from .sync import push

    project = _resolve_project(args.project)
    result = push(project, dry_run=args.dry_run)

    if not result["ok"]:
        print(f"错误: {result.get('error', '未知错误')}")
        sys.exit(1)

    if result.get("dry_run"):
        print(f"[dry-run] 将推送 {result['sessions_count']} 个会话:")
        for sid in result.get("session_ids", []):
            print(f"  - {sid}")
        return

    print(f"已推送 {result['sessions_count']} 个会话")
    for sid in result.get("session_ids", []):
        print(f"  - {sid}")


def cmd_pull(args: argparse.Namespace) -> None:
    from .sync import pull

    project = _resolve_project(args.project)
    result = pull(project, dry_run=args.dry_run, no_backup=args.no_backup)

    if not result["ok"]:
        print(f"错误: {result.get('error', '未知错误')}")
        sys.exit(1)

    if result.get("dry_run"):
        print(f"[dry-run] 将执行以下操作:")
        for action in result.get("actions", []):
            print(f"  - {action}")
        return

    msg = f"已恢复 {result['sessions_count']} 个会话"
    if result.get("needs_remap"):
        msg += f" (路径已重映射: {result['source_path']} -> {result['current_path']})"
    print(msg)


def cmd_status(args: argparse.Namespace) -> None:
    from .sync import status

    project = _resolve_project(args.project)
    result = status(project)

    if not result["ok"]:
        print(f"错误: {result.get('error', '未知错误')}")
        sys.exit(1)

    print(f"项目: {result['current_path']}")
    print(f"本地会话: {result['local_count']}  同步存储: {result['sync_count']}")
    print(f"未推送: {result['unpushed']}")
    print(f"未恢复: {result['unpulled']}")
    if result.get("last_push_time"):
        print(f"最后推送: {result['last_push_time']}")
    if result.get("last_pull_time"):
        print(f"最后恢复: {result['last_pull_time']}")
    if result.get("claude_running"):
        print("注意: Claude Code 似乎正在该项目中运行")
    if result.get("recorded_paths"):
        print(f"已记录设备路径: {result['recorded_paths']}")


def cmd_init(args: argparse.Namespace) -> None:
    from .sync import init_sync

    project = _resolve_project(args.project)
    result = init_sync(project)

    if not result["ok"]:
        print(f"错误: {result.get('error', '未知错误')}")
        sys.exit(1)

    print(f"已初始化同步目录: {result['sync_dir']}")
    for item in result.get("created", []):
        print(f"  + {item}")


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="claude-sync",
        description="Claude Code 会话跨设备同步工具",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_push = subparsers.add_parser("push", help="将会话数据备份到项目 .claude/claude-sync/")
    p_push.add_argument("--project", "-p", help="项目路径（默认当前目录）")
    p_push.add_argument("--dry-run", action="store_true", help="预览而不实际执行")

    p_pull = subparsers.add_parser("pull", help="从项目 .claude/claude-sync/ 恢复会话数据")
    p_pull.add_argument("--project", "-p", help="项目路径（默认当前目录）")
    p_pull.add_argument("--dry-run", action="store_true", help="预览而不实际执行")
    p_pull.add_argument("--no-backup", action="store_true", help="跳过恢复前的安全备份")

    p_status = subparsers.add_parser("status", help="查看同步状态")
    p_status.add_argument("--project", "-p", help="项目路径（默认当前目录）")

    p_init = subparsers.add_parser("init", help="初始化项目的同步目录结构")
    p_init.add_argument("--project", "-p", help="项目路径（默认当前目录）")

    args = parser.parse_args()

    command_map = {
        "push": cmd_push,
        "pull": cmd_pull,
        "status": cmd_status,
        "init": cmd_init,
    }

    cmd = command_map.get(args.command)
    if cmd:
        cmd(args)
