# 迁移已有 StoryForge 数据

1. 停止服务并备份当前 backend/storyforge.db、backend/uploads 和本地配置。若从 main 的 storyforge_current 迁入，单独备份那里的数据库和 uploads。使用 SQLite backup 获取一致副本。
2. 直接运行 uvicorn 不会自动导入 main 的作品。使用 bash start.command 可在首次启动时创建 main 数据的独立副本，详见 README。要单独验证另一套数据，请在隔离的工作副本里使用配套数据库副本和 uploads，保留相对路径。STORYFORGE_DB 只切换数据库。两套库都已有作品时请勿互相覆盖或直接按 ID 拼接。
3. 两端首次启动会自动补齐缺失的 publications 表和 ai_jobs 的 art_pending_json、art_decision_json、art_note 列。旧作品没有快照时需在作者端核对后点击「更新发布」。不会自动公开草稿。
4. 将所需本地配置填写到 backend/.env，按[启动说明](../README.md)运行。不要提交数据库、原稿、上传目录或密钥。
5. 回滚代码前停止服务。若需回到升级前的数据状态，请先另存新增作品，再从配对备份恢复数据库和上传目录。Git 回滚不还原本地数据。

通过 file 协议保存在浏览器中的作品不会自动导入 SQLite。保留原浏览器数据和旧文件路径，确认迁移完成前请勿清理站点数据。
