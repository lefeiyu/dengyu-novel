# 清理与迁移清单

基线为本地备份分支 backup/pre-cleanup-7909a8e，提交 7909a8e。范围为 Git 跟踪的文件。

## 回滚

先停止两个进程，备份当前 SQLite、上传目录和未提交的工作。工作区干净后执行以下命令，从备份创建恢复分支。Git 不会恢复未跟踪的数据或外部数据库。

```bash
git switch -c restore/pre-cleanup backup/pre-cleanup-7909a8e
```

## 删除文件（13 项）

旧站点及其专用样例、启动器、浏览器脚本和编译缓存已删除。浏览器验证由 tests 下的双端流程替代。

- `launch.py`
- `live_check.py`
- `smoke.py`
- `start.command`
- `storyforge_story_editor_v6/storyforge_current/__pycache__/ai_pipeline.cpython-313.pyc`
- `storyforge_story_editor_v6/storyforge_current/__pycache__/ai_pipeline.cpython-39.pyc`
- `storyforge_story_editor_v6/storyforge_current/__pycache__/app.cpython-39.pyc`
- `web/assets.js`
- `web/example.txt`
- `web/harbor.svg`
- `web/index.html`
- `web/reader.js`
- `web/studio.js`

## 迁移、拆分与合并

下表列出旧路径的去向。两个单文件页面已拆成模板、样式和脚本。原根 README 已改写，后台的数据库与资源挂载代码从创作者入口提取。

| 原路径 | 现位置 |
| --- | --- |
| `.env.example` | `backend/compat/.env.example` |
| `SOURCES` | `backend/compat/SOURCES` |
| `app.py` | `backend/compat/app.py` |
| `assets.py` | `backend/compat/assets.py` |
| `evidence.py` | `backend/compat/evidence.py` |
| `example.json` | `backend/compat/example.json` |
| `models.py` | `backend/compat/models.py` |
| `storyforge_story_editor_v6/storyforge_current/MIGRATION_GUIDE.md` | `docs/MIGRATION_GUIDE.md` |
| `storyforge_story_editor_v6/storyforge_current/README.md` | `docs/creator.md` |
| `storyforge_story_editor_v6/storyforge_current/ai_pipeline.py` | `backend/ai_pipeline.py` |
| `storyforge_story_editor_v6/storyforge_current/app.py` | `backend/creator.py` |
| `storyforge_story_editor_v6/storyforge_current/playback.js` | `frontend/shared/playback.js` |
| `storyforge_story_editor_v6/storyforge_current/publication.py` | `backend/publication.py` |
| `storyforge_story_editor_v6/storyforge_current/reader.html` | `frontend/reader/` |
| `storyforge_story_editor_v6/storyforge_current/reader.py` | `backend/reader.py` |
| `storyforge_story_editor_v6/storyforge_current/requirements.txt` | `requirements.txt` |
| `storyforge_story_editor_v6/storyforge_current/smoke_reader.py` | `tests/smoke_reader.py` |
| `storyforge_story_editor_v6/storyforge_current/storyforge.db` | `backend/storyforge.db` |
| `storyforge_story_editor_v6/storyforge_current/storyforge_creator_center.html` | `frontend/creator/` |
| `storyforge_story_editor_v6/storyforge_current/uploads/novels/02ddc11256af4149a22f96d5bf65067e.docx` | `backend/uploads/novels/02ddc11256af4149a22f96d5bf65067e.docx` |
| `storyforge_story_editor_v6/storyforge_current/uploads/novels/2acebb733cc7403c83677e7b4176e7c0.docx` | `backend/uploads/novels/2acebb733cc7403c83677e7b4176e7c0.docx` |
| `storyforge_story_editor_v6/storyforge_current/uploads/novels/4f0e2b3ca05e41fd9ecd746420309fef.docx` | `backend/uploads/novels/4f0e2b3ca05e41fd9ecd746420309fef.docx` |
| `storyforge_story_editor_v6/storyforge_current/uploads/novels/577ed832069c40e4a378e95be69ae3d5.docx` | `backend/uploads/novels/577ed832069c40e4a378e95be69ae3d5.docx` |
| `storyforge_story_editor_v6/storyforge_current/uploads/novels/mock_test.txt` | `backend/uploads/novels/mock_test.txt` |
| `storyforge_story_editor_v6/storyforge_current/对照实验说明.md` | `docs/对照实验说明.md` |
| `test_app.py` | `backend/compat/test_app.py` |
| `trace_run.py` | `backend/compat/trace_run.py` |
| `vendor/InteractiveNarrativesUsingLLM.LICENSE` | `backend/compat/vendor/InteractiveNarrativesUsingLLM.LICENSE` |
| `vendor/StoryWeaver.LICENSE` | `backend/compat/vendor/StoryWeaver.LICENSE` |
| `vendor/Text-Adventure-TUI.LICENSE` | `backend/compat/vendor/Text-Adventure-TUI.LICENSE` |
| `vendor/cache.py` | `backend/compat/vendor/cache.py` |
| `vendor/data_structures.py` | `backend/compat/vendor/data_structures.py` |
| `vendor/game_state_manager.py` | `backend/compat/vendor/game_state_manager.py` |
| `vendor/pass_relations.py` | `backend/compat/vendor/pass_relations.py` |
| `vendor/pass_structure.py` | `backend/compat/vendor/pass_structure.py` |
| `vendor/txt.py` | `backend/compat/vendor/txt.py` |
| `workflow.py` | `backend/compat/workflow.py` |

## 保留及新增文件（共 57 项）

```text
.gitignore
README.md
backend/.env.example
backend/__init__.py
backend/ai_pipeline.py
backend/compat/.env.example
backend/compat/SOURCES
backend/compat/app.py
backend/compat/assets.py
backend/compat/evidence.py
backend/compat/example.json
backend/compat/models.py
backend/compat/test_app.py
backend/compat/trace_run.py
backend/compat/vendor/InteractiveNarrativesUsingLLM.LICENSE
backend/compat/vendor/StoryWeaver.LICENSE
backend/compat/vendor/Text-Adventure-TUI.LICENSE
backend/compat/vendor/cache.py
backend/compat/vendor/data_structures.py
backend/compat/vendor/game_state_manager.py
backend/compat/vendor/pass_relations.py
backend/compat/vendor/pass_structure.py
backend/compat/vendor/txt.py
backend/compat/workflow.py
backend/creator.py
backend/database.py
backend/frontend.py
backend/publication.py
backend/reader.py
backend/storyforge.db
backend/uploads/novels/02ddc11256af4149a22f96d5bf65067e.docx
backend/uploads/novels/2acebb733cc7403c83677e7b4176e7c0.docx
backend/uploads/novels/4f0e2b3ca05e41fd9ecd746420309fef.docx
backend/uploads/novels/577ed832069c40e4a378e95be69ae3d5.docx
backend/uploads/novels/mock_test.txt
docs/MIGRATION_GUIDE.md
docs/creator.md
docs/inventory.md
docs/对照实验说明.md
frontend/creator/assets/characters.js
frontend/creator/assets/editor.js
frontend/creator/assets/main.js
frontend/creator/assets/preview.js
frontend/creator/assets/scenes.js
frontend/creator/assets/style.css
frontend/creator/assets/tracks.js
frontend/creator/index.html
frontend/reader/assets/main.js
frontend/reader/assets/style.css
frontend/reader/index.html
frontend/shared/playback.js
requirements-dev.txt
requirements.txt
tests/__init__.py
tests/browser.py
tests/pipeline.py
tests/smoke_reader.py
```
