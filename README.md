# Claude Sync

Claude Code 会话跨设备同步工具。将某个项目下的所有 Claude Code 对话同步到项目仓库中，通过 Git 在多台设备间共享。

## 解决的问题

Claude Code CLI 的会话数据默认存在 `~/.claude/projects/` 下，按设备本地的绝对路径组织。同一份项目代码在不同设备上路径不同，对话无法互通。

本工具将项目级会话数据存储到项目目录的 `.claude/claude-sync/` 下，随项目代码一起用 Git 管理。换设备 clone 下来后一键恢复，支持跨平台路径自动适配和智能合并。

## 安装

```bash
# 进入本工具目录
cd claude-code-vault-sync

# 安装（开发模式）
pip install -e .
```

安装后即可在任何目录使用 `claude-sync` 命令。也可以通过 `python -m claude_sync` 直接运行，无需安装。

## 快速开始

假设你有一个项目 `my-project`，已用 Git 管理。

### 1. 初始化

在项目根目录执行：

```bash
cd my-project
claude-sync init
```

这会在项目下创建 `.claude/claude-sync/` 目录结构：

```
.claude/claude-sync/
  sessions/        # 会话数据存放处
  backups/         # 恢复前自动备份
  sync-meta.json   # 同步元数据（记录设备路径等）
```

### 2. 备份会话（本设备 → 项目）

```bash
# 确认 Claude Code 已退出，然后执行
claude-sync push
```

这会把当前项目在 `~/.claude/projects/` 下的所有会话（包括子代理对话）复制到 `.claude/claude-sync/sessions/`。

### 3. 提交到 Git

```bash
git add .claude/claude-sync/
git commit -m "同步 Claude Code 会话"
git push
```

### 4. 在另一台设备上恢复

```bash
# clone 项目后
git pull

# 恢复会话
claude-sync pull
```

恢复时会自动检测设备路径是否变化，不同则做路径重映射。已有本地会话不会丢失，会和远程数据智能合并。

## 命令参考

### `claude-sync init`

初始化项目的同步目录。

```
claude-sync init [--project PATH]
```

- `--project, -p`：项目路径，默认为当前目录

### `claude-sync push`

将本设备上的会话备份到项目目录。

```
claude-sync push [--project PATH] [--dry-run]
```

- `--dry-run`：预览将要备份的会话，不实际执行
- 如果 Claude Code 正在该项目中运行，会给出警告

### `claude-sync pull`

从项目目录恢复会话到本设备。

```
claude-sync pull [--project PATH] [--dry-run] [--no-backup]
```

- `--dry-run`：预览将要执行的操作
- `--no-backup`：跳过恢复前的安全备份
- 恢复前会自动备份现有数据到 `.claude/claude-sync/backups/`

### `claude-sync status`

查看当前项目的同步状态。

```
claude-sync status [--project PATH]
```

输出示例：

```
项目: /Users/fenton/Code/my-project
本地会话: 5  同步存储: 5
未推送: []
未恢复: []
最后推送: 2026-04-27T13:00:00Z
```

## 典型工作流

```
┌──────────────────────────────────────────┐
│                 设备 A                    │
│                                          │
│  cd my-project                           │
│  claude-sync push    ← 备份到项目目录      │
│  git add . && git commit && git push     │
└────────────────┬─────────────────────────┘
                 │  git push / pull
                 ▼
┌──────────────────────────────────────────┐
│                 设备 B                    │
│                                          │
│  cd my-project                           │
│  git pull                                │
│  claude-sync pull    ← 恢复到 ~/.claude/  │
│  # 使用 Claude Code，产生新对话...        │
│  claude-sync push    ← 备份回去           │
│  git commit && git push                  │
└──────────────────────────────────────────┘
```

## 智能合并

pull 时不会简单覆盖。对于同名的会话文件，工具会：

1. 读取双方的所有消息行
2. 按消息 `uuid` 去重（同一 uuid 保留时间戳更新的版本）
3. 按时间排序后写回

这样无论两台设备各自产生了多少对话，pull 后两边的内容都不会丢失。

## 路径重映射

不同设备上同一个项目的绝对路径可能不同：

- 用户名不同：`/Users/fenton/...` vs `/Users/bob/...`
- 操作系统不同：`/Users/fenton/...` vs `C:\Users\fenton\...`
- 盘符不同：`C:\Users\...` vs `D:\Projects\...`

工具通过以下机制实现无感跨设备同步：

1. **push 时自动清除**：复制时会话数据中的 `cwd`（工作目录）字段被清空，同步目录不保存任何设备特定路径，避免 Git 产生无意义变更
2. **pull 时自动恢复**：恢复时会根据当前设备路径填充 `cwd`，Claude Code 看到的路径始终正确
3. **旧路径引用修复**：若对话消息中内嵌了旧设备的绝对路径（如文件引用），pull 也会一并替换为当前设备路径

> 简言之：同步目录中存储的是"不含设备路径"的通用会话数据，每台设备 pull 时自动注入自己的路径。

## 注意事项

- **push 前请退出 Claude Code**：Claude Code 在退出时才将会话写入磁盘，运行中 push 可能导致数据不完整
- **`.claude/claude-sync/` 应该纳入 Git 跟踪**：这是会话同步的载体
- **首次在新设备 pull 前确保 `git pull` 已获取最新数据**
- **工具只同步会话数据**，不同步 history.jsonl、todos、file-history 等
