# StoryForge DeepSeek 单 Key 版迁移说明

## 本版改动

- Agent 1、2、3、5 的所有文字模型请求统一使用 `DEEPSEEK_API_KEY`。
- 统一默认模型为 `deepseek-flash`，Base URL 为 `https://api.deepseek.com`。
- Agent 3 的对白润色也由同一个 DeepSeek 模型完成，不再调用 MiniMax。
- 移除 Kimi、Qwen、GLM、MiniMax 的独立 Key 和模型配置。
- Agent 4 也使用同一个 DeepSeek Key 编写统一美术提示词；角色立绘、场景背景，以及 AI 封面由 Seedream/火山引擎 Ark 实际绘制，仍需可选的 `ARK_API_KEY`。
- 没有 `ARK_API_KEY` 时，文字剧情、人物档案和游戏节点仍可生成，只跳过图片文件生成。

## 全新安装

1. 解压 ZIP。
2. 在项目目录执行 `python -m venv .venv`，激活虚拟环境。
3. 执行 `python -m pip install -r requirements.txt`。
4. 复制 `.env.example` 为 `.env`。
5. 至少填写 `DEEPSEEK_API_KEY`；需要自动生成封面、立绘和背景时，再填写 `ARK_API_KEY`。
6. 执行 `python -m uvicorn app:app --reload`，打开 `http://127.0.0.1:8000`。

## 从 v6 旧目录升级

建议先备份旧目录和数据库。将本 ZIP 解压到一个新目录，确认作品数据库和 `uploads` 文件夹是否需要迁移；如需保留原作品数据，将旧目录的 `storyforge.db` 与 `uploads/` 复制到新目录（先关闭旧服务）。

不要直接沿用旧 `.env`。请根据新版 `.env.example` 新建 `.env`，填写 `DEEPSEEK_API_KEY`。删除旧的 Kimi/Qwen/GLM/MiniMax 配置，避免误以为它们仍被使用。图片生成仍可选择填写 `ARK_API_KEY`。

## Thinking 设置

`DEEPSEEK_THINKING=disabled` 默认关闭思考模式以减少延迟和成本。若复杂剧情推理质量不足，可改为 `enabled` 后重启服务。模型调用名 `deepseek-flash` 按 DeepSeek 官方文档设置。

## 安全

`.env` 只放在后端项目目录，不要放进 HTML、前端代码、截图或公开代码仓库。不要把真实 API Key 发给任何人。


## v8 升级说明

v8 不需要删除旧数据库。请先备份 `storyforge.db` 与整个 `uploads/` 文件夹，再用 v8 项目文件替换旧程序文件。保留旧 `.env`、数据库和 uploads 目录。

ARK_API_KEY 可以留空。此时 Agent 4 仍会调用 DeepSeek 生成角色/场景美术提示词，但跳过实际图片生成。即使图片 API 配置错误，图片任务也只记录警告，不再让整个文字工作流失败。


## v11 热修复
请重新运行 `python -m pip install -r requirements.txt`，新增 `json-repair` 依赖。其他数据库和 uploads 迁移方式不变。