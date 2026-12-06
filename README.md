# Oil Title for Orca

An Orca plugin that bridges Orca native Codex Chat turn-completion events (`agent.status.changed`) to [`oil-codex-title`](https://github.com/topics/codex), automatically maintaining clean `emoji 对象｜目标` chat titles while preserving manually edited titles.

将 Codex 插件 `oil-codex-title` 的自动命名能力桥接到 Orca 原生 Codex Chat：每轮对话成功结束后自动判断是否更新会话标题，并保留手动改名保护。

## Prerequisites / 前置条件

- **Orca** `>= 1.4.291`
- **Python 3** available in `PATH` (`py` / `python` on Windows, `python3` on macOS/Linux)
- **`oil-codex-title`** installed under `$CODEX_HOME/local-marketplaces/oil-codex-title/plugins/oil-codex-title/scripts` (default `~/.codex/...`), with its own model configuration enabled

## Install / 安装

```bash
orca plugin install chovvvvvy/orca-oil-title
```

Because this plugin runs a `trusted-worker` to invoke the local Orca CLI and `oil-codex-title` script, Orca will exit with `approval_required` and print an exact `--approve <fingerprint>` command. Review the granted permissions and re-run with that flag to enable:

```bash
orca plugin install chovvvvvy/orca-oil-title --approve <fingerprint>
```

To update later:

```bash
orca plugin update chovvvvvy.oil-title
```

## How It Works / 工作原理

1. Subscribes to Orca's `agent.status.changed` event for native chat panes (`structured-agent-session-<uuid>`).
2. On `done / success`, debounces for 2 seconds and runs `orca_title.py`.
3. `orca_title.py` verifies the session is a local native `codex` chat via `orca agent show` / `orca agent read`, delegates title generation and manual-title protection to `oil_codex_title.py`, and writes back updates with `orca chat rename`.

## Optional Environment Variables / 可选环境变量

| Variable | Description |
| --- | --- |
| `CODEX_HOME` | Custom Codex home directory (default: `~/.codex`) |
| `OIL_CODEX_TITLE_SCRIPTS` | Custom path to `oil-codex-title`'s `scripts/` directory |
| `OIL_TITLE_PYTHON` | Explicit Python 3 executable path |
| `ORCA_CLI_COMMAND` | Explicit Orca CLI executable path (provided automatically by Orca) |

## Disable or Uninstall / 停用或卸载

Disable in Orca **Settings → Plugins → Oil Title for Orca**, or via CLI:

```bash
orca plugin disable chovvvvvy.oil-title
orca plugin uninstall chovvvvvy.oil-title
```

## License

MIT. Naming workflow and configuration belong to `oil-codex-title` (MIT, Copyright (c) 2026 oil).
