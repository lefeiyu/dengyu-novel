"""Deterministic Story Integrity Engine for StoryForge.

The engine does not invent or rewrite story facts. It annotates provenance and
reports actionable structural/continuity/branch issues for author review.
"""
from __future__ import annotations
from collections import defaultdict, deque
import hashlib
from typing import Any
import re

SOURCE_TYPES = {"novel", "adaptation", "ai_interaction", "author_edited", "ORIGINAL", "EXPANDED", "INVENTED", "AUTHOR_EDITED"}
PROVENANCE_MAP = {"novel": "ORIGINAL", "ORIGINAL": "ORIGINAL", "adaptation": "EXPANDED", "EXPANDED": "EXPANDED", "ai_interaction": "INVENTED", "INVENTED": "INVENTED", "author_edited": "AUTHOR_EDITED", "AUTHOR_EDITED": "AUTHOR_EDITED"}
SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}


def _issue(items, severity, code, chapter, node_id, message, suggestion=""):
    items.append({"severity": severity, "code": code, "chapter": chapter,
                  "node_id": node_id or "", "message": message,
                  "suggestion": suggestion})


def _norm_quote(text: str) -> str:
    return re.sub(r"[\s，。！？、；：,.!?;:'\"“”‘’（）()【】\[\]—-]+", "", text or "")


def _tokens(text: str) -> set[str]:
    # Conservative Chinese/Latin name-like tokens; callers compare against known names.
    return set(re.findall(r"[\u4e00-\u9fff]{2,6}|[A-Za-z][A-Za-z0-9_-]{1,24}", text or ""))


def normalize_story(story: dict[str, Any], source_chapters: list[dict[str, str]] | None = None) -> dict[str, Any]:
    """Backfill schema defaults without deleting legacy fields or changing IDs."""
    story.setdefault("version", 4)
    story.setdefault("characters", [])
    story.setdefault("worldBible", {})
    story.setdefault("integrity", {})
    story.setdefault("flagsSchema", [])
    source_by_title = {x.get("title", ""): x.get("text", "") for x in (source_chapters or [])}
    story.setdefault("evidenceIndex", [])
    for chapter in story.get("chapters", []):
        chapter.setdefault("backgroundTracks", [])
        chapter.setdefault("characterTracks", [])
        chapter.setdefault("scenePlan", [])
        chapter.setdefault("plotOutline", {})
        for node in chapter.get("nodes", []):
            node.setdefault("source_type", "adaptation")
            if node.get("source_type") not in SOURCE_TYPES:
                node["source_type"] = "adaptation"
            node.setdefault("source_quote", "")
            node["provenance"] = PROVENANCE_MAP.get(node.get("source_type", "adaptation"), "EXPANDED")
            node.setdefault("source_ref", {})
            node.setdefault("beat_id", "")
            node.setdefault("function", "")
            node.setdefault("conditions", {"requiresFlags": [], "forbiddenFlags": []})
            node.setdefault("effects", {"setFlags": [], "clearFlags": []})
            if node.get("type") == "choice":
                for choice in node.get("choices", []):
                    choice.setdefault("id", "")
                    choice.setdefault("conditions", {"requiresFlags": [], "forbiddenFlags": []})
                    choice.setdefault("effects", {"setFlags": [], "clearFlags": []})
    return story


def audit_story(story: dict[str, Any], source_chapters: list[dict[str, str]] | None = None) -> dict[str, Any]:
    """Run deterministic provenance, continuity, timeline and graph checks."""
    source_chapters = source_chapters or []
    source_by_title = {x.get("title", ""): x.get("text", "") for x in source_chapters}
    evidence_index = {x.get("id"): x for x in story.get("evidenceIndex", []) if isinstance(x, dict) and x.get("id")}
    known_chars = {str(c.get("name", "")).strip() for c in story.get("characters", []) if c.get("name")}
    bible = story.get("worldBible") or {}
    known_locations = {str(x.get("name", "")).strip() for x in bible.get("locations", []) if x.get("name")}
    issues: list[dict[str, Any]] = []
    for character in story.get("characters", []):
        cname = str(character.get("name", "")).strip()
        relations = character.get("relations", [])
        if isinstance(relations, str):
            try:
                import json
                relations = json.loads(relations)
            except Exception:
                relations = []
        for relation in relations if isinstance(relations, list) else []:
            target = str(relation.get("target", "")).strip() if isinstance(relation, dict) else ""
            if target and known_chars and target not in known_chars:
                _issue(issues, "warning", "UNKNOWN_RELATION_TARGET", "人物资料", cname,
                       f"人物「{cname}」的关系对象「{target}」不在人物档案中。",
                       "核对人物别名，或补充关系对象的人物档案。")
    total_nodes = total_choices = 0
    source_verified = source_unverified = 0
    chapter_graphs = []

    for chapter in story.get("chapters", []):
        title = chapter.get("title", "未命名章节")
        nodes = chapter.get("nodes", [])
        ids = {n.get("id") for n in nodes if n.get("id")}
        index = {n.get("id"): i for i, n in enumerate(nodes)}
        adjacency: dict[str, list[str]] = defaultdict(list)
        total_nodes += len(nodes)
        src_text = source_by_title.get(title, "")
        if not src_text:
            # Chapter title may be modified in editor; use source_title aliases where possible.
            src_text = next((v for k, v in source_by_title.items() if k in title or title in k), "")

        prev_narration = False
        for node in nodes:
            nid, typ = node.get("id", ""), node.get("type", "")
            text = (node.get("text") or "").strip()
            quote = (node.get("source_quote") or "").strip()
            source_type = node.get("source_type", "adaptation")
            if typ not in {"scene", "narration", "dialogue", "choice", "ending", "end"}:
                _issue(issues, "error", "UNKNOWN_NODE_TYPE", title, nid, f"节点类型不受支持：{typ}", "将节点类型改为场景、旁白、对白、选项或结局。")
            if typ in {"dialogue", "narration"} and not text:
                _issue(issues, "warning", "EMPTY_TEXT", title, nid, "对白或旁白节点没有正文。", "补充内容，或删除空节点。")
            canonical = PROVENANCE_MAP.get(source_type, "EXPANDED")
            node["provenance"] = canonical
            if canonical == "ORIGINAL":
                matched_paragraph = None
                paragraphs = [x.strip() for x in re.split(r"\n\s*\n", src_text) if x.strip()]
                if quote and src_text:
                    matched_paragraph = next((i for i, paragraph in enumerate(paragraphs, 1)
                                              if quote in paragraph or _norm_quote(quote) in _norm_quote(paragraph)), None)
                if matched_paragraph:
                    source_verified += 1
                    node["provenance_status"] = "verified"
                    evidence_id = f"source_{len(source_chapters):02d}_{matched_paragraph:05d}_{int(hashlib.sha1(title.encode('utf-8')).hexdigest()[:5], 16):05d}"
                    evidence_index.setdefault(evidence_id, {"id": evidence_id, "chapter": title, "paragraph": matched_paragraph,
                                                              "excerpt": paragraphs[matched_paragraph - 1][:600]})
                    node["source_ref"] = {"evidence_id": evidence_id, "chapter": title, "paragraph": matched_paragraph, "quote": quote}
                else:
                    source_unverified += 1
                    node["provenance_status"] = "unverified"
                    node["source_ref"] = {"chapter": title, "paragraph": None, "quote": quote}
                    _issue(issues, "warning", "SOURCE_QUOTE_UNVERIFIED", title, nid,
                           "标记为原著保留，但原文依据未能在对应章节段落中精确匹配。",
                           "检查引文是否准确、章节是否对应；无法确认时改为‘原著改编’或人工核实。")
            elif canonical == "INVENTED":
                node["provenance_status"] = "ai_added"
                node["source_ref"] = {"chapter": title, "paragraph": None, "quote": quote}
            else:
                node["provenance_status"] = "derived_or_edited"

            if typ == "narration" and len(text) > 90:
                _issue(issues, "error", "LONG_NARRATION", title, nid,
                       f"旁白长度为 {len(text)} 字，超过 90 字的发布检查阈值。",
                       "拆成场景演出、角色动作、对白和必要的短旁白。")
            elif typ == "narration" and len(text) > 45:
                _issue(issues, "warning", "NARRATION_REVIEW", title, nid,
                       f"旁白长度为 {len(text)} 字，建议检查是否在复述画面。",
                       "优先把可视化信息交给背景、立绘和动作表现。")

            locked_tpl = bool((story.get("styleTemplate") or {}).get("locked"))
            if locked_tpl:
                if typ == "dialogue" and len(text) > 60:
                    _issue(issues, "warning", "DIALOGUE_OVER_60", title, nid,
                           f"对白 {len(text)} 字超过模板 60 字硬上限。", "拆成发言—反应—再发言，或用镜头动作回应。")
                if typ == "scene" and len(text) > 12:
                    _issue(issues, "warning", "SCENE_TEXT_LONG", title, nid,
                           f"场景节点文本 {len(text)} 字，超过模板建议的 12 字。", "场景节点只负责切场，设定交给画面与对白。")
            speaker = (node.get("speaker") or "").strip()
            if typ == "dialogue" and speaker and known_chars and speaker not in known_chars:
                _issue(issues, "warning", "UNKNOWN_SPEAKER", title, nid,
                       f"对白说话者「{speaker}」不在人物档案中。", "核对角色名称、别名或补充人物档案。")
            if (story.get("styleTemplate") or {}).get("locked") and typ == "narration" and prev_narration:
                _issue(issues, "warning", "CONSECUTIVE_NARRATION", title, nid,
                       "连续出现旁白节点，违反模板‘旁白不连续’规则。", "在两条旁白之间插入动作、镜头反应或角色对白。")
            prev_narration = (typ == "narration")
            scene_name = (node.get("scene_name") or (node.get("direction") or {}).get("background") or "").strip()
            if scene_name and known_locations and scene_name not in known_locations:
                _issue(issues, "info", "LOCATION_NOT_IN_BIBLE", title, nid,
                       f"场景「{scene_name}」未在世界观地点库中找到。", "核对是否为地点别名，或补充地点资料。")

            if typ == "choice":
                choices = node.get("choices") or []
                total_choices += len(choices)
                if len(choices) < 2 and not chapter.get('storyGraph'):
                    _issue(issues, "error", "CHOICE_TOO_FEW", title, nid, "互动节点少于两个选项。")
                targets = []
                for c in choices:
                    target = c.get("targetId")
                    if not target or target not in ids:
                        _issue(issues, "error", "INVALID_CHOICE_TARGET", title, nid,
                               f"选项「{c.get('text', '未命名')}」没有有效目标节点。", "连接到本章节中存在的节点。")
                    else:
                        targets.append(target); adjacency[nid].append(target)
                    effects = c.get("effects") or {}
                    cond = c.get("conditions") or {}
                    for field, values in (("requiresFlags", cond.get("requiresFlags", [])), ("forbiddenFlags", cond.get("forbiddenFlags", [])), ("setFlags", effects.get("setFlags", [])), ("clearFlags", effects.get("clearFlags", []))):
                        if not isinstance(values, list) or any(not isinstance(v, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,47}", v) for v in values):
                            _issue(issues, "error", "INVALID_FLAG_FORMAT", title, nid,
                                   f"选项的 {field} 必须是 snake_case 字符串数组。",
                                   "例如 trust_baimu、found_letter。")
                    if not any(effects.get(k) for k in ("setFlags", "clearFlags")) and not any(cond.get(k) for k in ("requiresFlags", "forbiddenFlags")):
                        _issue(issues, "info", "CHOICE_NO_STATE_EFFECT", title, nid,
                               f"选项「{c.get('text', '未命名')}」没有状态条件或 Flag 效果。",
                               "如果选项应该影响后续内容，可设置 Flag；纯态度选择也可以保留。")
                if len(targets) != len(set(targets)):
                    _issue(issues, "warning", "CHOICES_SAME_TARGET", title, nid,
                           "多个选项指向同一个后续节点，可能缺少独立反馈。",
                           "为选项增加不同反馈节点，再在反馈后汇合。")
            elif typ not in {"end", "ending"}:
                # Sequential edge is the default runtime behavior; endings terminate the chapter.
                i = index.get(nid, -1)
                successor = node.get("nextId")
                if not successor and not node.get("flowStop"):
                    successor = next((other.get("id") for other in nodes[i+1:] if not other.get("branchOnly")), None)
                if successor in ids:
                    adjacency[nid].append(successor)

        # Mainline coverage: every event marked must_preserve should appear in at least one script beat.
        outline_events = (chapter.get("plotOutline") or {}).get("events", [])
        represented_beats = {str(n.get("beat_id")) for n in nodes if n.get("beat_id")}
        for event in outline_events:
            if event.get("must_preserve"):
                event_id = str(event.get("event_id", ""))
                if event_id and event_id not in represented_beats:
                    _issue(issues, "warning", "MUST_PRESERVE_EVENT_NOT_MAPPED", title, "",
                           f"剧情骨架中的关键事件 {event_id} 尚未关联到剧本节点。",
                           "确认该事件是否被改编/合并；若保留，应将对应节点的 beat_id 关联到该事件。")

        # Reachability from first node. Choice targets are explicit; ordinary nodes advance sequentially.
        if nodes:
            visited, queue = set(), deque([nodes[0].get("id")])
            while queue:
                current = queue.popleft()
                if not current or current in visited: continue
                visited.add(current)
                queue.extend(x for x in adjacency.get(current, []) if x and x not in visited)
            for node in nodes:
                nid = node.get("id")
                if nid and nid not in visited:
                    _issue(issues, "warning", "UNREACHABLE_NODE", title, nid,
                           f"节点「{node.get('title') or nid}」从本章起点无法到达。", "检查选项连接、节点顺序或删除废弃节点。")
            # Detect cycles with Kahn's algorithm (safe for large chapters; no recursion).
            indegree = {nid: 0 for nid in ids}
            for src, targets in adjacency.items():
                for target in targets:
                    if target in indegree: indegree[target] += 1
            ready = deque(nid for nid, degree in indegree.items() if degree == 0)
            removed = 0
            while ready:
                current = ready.popleft(); removed += 1
                for target in adjacency.get(current, []):
                    if target in indegree:
                        indegree[target] -= 1
                        if indegree[target] == 0: ready.append(target)
            cycle_found = removed < len(ids)
            if cycle_found:
                _issue(issues, "warning", "POSSIBLE_BRANCH_CYCLE", title, "",
                       "剧情跳转图中存在循环路径，可能导致玩家重复进入节点。",
                       "检查是否为有意设计的循环；若不是，请调整 targetId。")
        chapter_graphs.append({"chapter": title, "node_count": len(nodes), "reachable_count": len(visited) if nodes else 0})

    story["evidenceIndex"] = list(evidence_index.values())
    issues.sort(key=lambda x: (SEVERITY_ORDER.get(x["severity"], 9), x.get("chapter", ""), x.get("node_id", "")))
    counts = {s: sum(1 for x in issues if x["severity"] == s) for s in ("error", "warning", "info")}
    layer_codes = {
        "structure": {"UNKNOWN_NODE_TYPE", "EMPTY_TEXT", "UNREACHABLE_NODE", "CONSECUTIVE_NARRATION", "SCENE_TEXT_LONG"},
        "provenance": {"SOURCE_QUOTE_UNVERIFIED", "AI_INTERACTION_HAS_REFERENCE"},
        "character": {"UNKNOWN_SPEAKER", "UNKNOWN_RELATION_TARGET", "DIALOGUE_OVER_60"},
        "timeline": {"MUST_PRESERVE_EVENT_NOT_MAPPED", "LOCATION_NOT_IN_BIBLE"},
        "causality": {"POSSIBLE_BRANCH_CYCLE"},
        "branching": {"CHOICE_TOO_FEW", "INVALID_CHOICE_TARGET", "CHOICES_SAME_TARGET", "CHOICE_NO_STATE_EFFECT", "INVALID_FLAG_FORMAT"},
    }
    layers = {name: {"issues": sum(1 for issue in issues if issue["code"] in codes),
                     "errors": sum(1 for issue in issues if issue["code"] in codes and issue["severity"] == "error"),
                     "warnings": sum(1 for issue in issues if issue["code"] in codes and issue["severity"] == "warning")}
              for name, codes in layer_codes.items()}
    return {
        "engine_version": "1.1.0", "layers": layers, "status": "blocked" if counts["error"] else ("review" if counts["warning"] else "passed"),
        "summary": {"chapters": len(story.get("chapters", [])), "nodes": total_nodes,
                    "choices": total_choices, "source_quotes_verified": source_verified,
                    "source_quotes_unverified": source_unverified, "errors": counts["error"],
                    "warnings": counts["warning"], "info": counts["info"]},
        "chapter_graphs": chapter_graphs, "issues": issues,
    }
