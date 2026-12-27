# 迁移已有 StoryForge 数据

1. 停止两个服务，完整备份原 storyforge_story_editor_v6/storyforge_current 下的数据库、uploads 和本地配置。如启用 SQLite WAL，请用 SQLite 备份功能获取一致副本。
2. 此次 Git 移动保留了仓库中的数据库和上传文件。若另有本地作品，先核对来源和目标，再把匹配的数据库副本及 uploads 迁到 backend 下，保留 uploads 内的相对路径。不要覆盖已有作品或合并不匹配的库。也可让两个进程通过 STORYFORGE_DB 指向同一外部数据库副本。
3. 将原 StoryForge 的本地密钥配置迁至 backend/.env。旧根目录 LLM_PROVIDER 等配置仅适用于 backend/compat。不要提交密钥。
4. 按[启动说明](../README.md)启动。旧库中只有 published 标记而没有发布快照的作品，需要在作品管理点击更新发布。检查作品和素材后再对外开放书房。

通过 file 协议保存在浏览器中的作品不会自动导入 SQLite。保留原浏览器数据和旧文件路径，确认迁移完成前请勿清理站点数据。
