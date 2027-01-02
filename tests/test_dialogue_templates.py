import json
import os
import unittest
from unittest.mock import patch

from backend import dialogue_templates as dt
from backend import narrative_pipeline as npipeline
from backend.ai_pipeline import split_chapters


class DialogueTemplateTests(unittest.TestCase):
    def sample_canon(self):
        return dt.normalize_book_canon({
            "book": {"title": "雾港来信", "era": "维多利亚时代", "region": "英国", "narrative_voice": "英式克制反讽"},
            "casting": {"primary_voice_family": "D3", "recommended_engines": ["L1"], "recommended_story_modes": ["S2"]},
            "characters": [
                {
                    "name": "艾琳", "aliases": ["艾琳小姐"], "mask": "冷淡体面的庄园女主人",
                    "want": "找回被拿走的信", "need": "承认自己也需要别人帮助", "wound": "曾被最信任的人公开抛弃",
                    "lie": "只要不求助就永远不会受伤", "defense": "用礼貌的反问把话题推回去",
                    "moral_line": "不拿无辜仆人顶罪",
                    "secret": {"content": "她已把「玫瑰庄园的契约」交给了别人", "reveal_chapter": 5,
                               "knowers": ["艾琳"], "forbidden_terms": ["玫瑰庄园的契约"]},
                    "voice": {"family": "D3", "subvariant": "D3-R", "sentence_len": [10, 26], "syntax": "礼貌、间接、带反讽",
                              "address": {"管家": "先生"}, "lexicon": ["信笺", "茶碟"], "taboo": ["掌柜"], "profanity": 0, "humor": 1},
                    "arc": [{"chapter": 1, "stage": "面具", "note": "滴水不漏"}, {"chapter": 5, "stage": "崩塌", "note": "第一次求助"}],
                    "voice_shift": ["第5章后句子变短"],
                },
                {"name": "老周", "surface": {}, "arc": [], "voice": {}},
            ],
            "relationships": [{"a": "艾琳", "b": "老周", "surface": "主仆", "power": "名义上艾琳占优", "address": {"a_to_b": "老周", "b_to_a": "小姐"}}],
            "seeds": [{
                "id": "seed_001", "plant_chapter": 1, "plant_quote": "他把铜铃放在桌上", "surface_meaning": "普通旧铃铛",
                "true_meaning": "铜铃能打开「北港暗门」", "payoff_chapter": 6, "status": "planted",
                "knowers": [], "allowed_hint_chapters": [2, 3], "forbidden_terms": ["北港暗门"],
            }],
            "world_lexicon": [{"term": "潮汐钟", "meaning": "港口计时器", "register": "通用", "first_chapter": 1, "allowed_speakers": []},
                              {"term": "圣铸铭文", "meaning": "后文术语", "register": "礼仪", "first_chapter": 4, "allowed_speakers": []}],
            "timeline": [{"chapter": 1, "when": "雨夜", "what_changed": "来信"}],
        }, {"era": "维多利亚时代", "region": "英国"}, [{"title": "第1章", "text": ""}] * 6)

    def test_split_chapters_not_truncated_at_40(self):
        text = "\n".join(f"第{i}章 标题\n这是第{i}章的正文内容，长度足够超过二十个字以上。" for i in range(1, 46))
        self.assertEqual(len(split_chapters(text)), 45)

    def test_catalog_and_presets(self):
        cat = dt.public_catalog()
        self.assertEqual(len(dt.get_pack()["voice_families"]), 6)
        self.assertEqual(len(dt.get_pack()["dialogue_engines"]), 5)
        self.assertEqual(len(dt.get_pack()["story_modes"]), 5)
        self.assertEqual(len(dt.get_pack()["presets"]), 6)
        ids = {p["id"] for p in cat["presets"]}
        self.assertTrue({"P1", "P2", "P3", "P3-A", "P4", "P5", "P6", "P6-S"}.issubset(ids))

    def test_style_selection_decoupled_from_visual_template(self):
        # 画面模板 T3 不能决定声线：爱丽丝在西式荒诞语域，不是中式江湖。
        s = dt.choose_style({"template_id": "T3"}, sample_text="爱丽丝梦游仙境 英国 童话 红心王后 荒诞")
        self.assertEqual((s["preset_id"], s["voice_lock"], s["engine"], s["story_mode"]), ("P3-A", "D3-F", "L5", "S5"))
        p1 = dt.choose_style({"dialogue_preset": "P1", "template_id": "T1"})
        self.assertEqual((p1["voice_lock"], p1["engine"], p1["story_mode"]), ("D1", "L1", "S1"))
        jianghu = dt.choose_style({}, sample_text="武侠 江湖 客栈 掌柜 门派 镖局 散修 码头")
        self.assertEqual(jianghu["voice_family"], "D1")
        court = dt.choose_style({}, sample_text="宫廷 朝堂 皇帝 陛下 丞相 世家 后宫 官制")
        self.assertEqual(court["voice_family"], "D2")
        modern = dt.choose_style({}, sample_text="校园 青春 恋爱 家庭 日常 地铁 租房 治愈")
        self.assertEqual(modern["voice_family"], "D4")
        crime = dt.choose_style({}, sample_text="悬疑 推理 谋杀 刑警 审讯 证词 证据 嫌疑人 不在场证明")
        self.assertEqual(crime["voice_family"], "D5")
        # 显式人物声线与整书覆盖
        custom = dt.choose_style({"dialogue_preset": "P3", "voice_family": "D3-F", "dialogue_engine": "L5"})
        self.assertEqual((custom["voice_family"], custom["voice_lock"], custom["engine"]), ("D3", "D3-F", "L5"))

    def test_stage_thinking_policy(self):
        env = {"DEEPSEEK_THINKING": "disabled", "STORYFORGE_THINKING_POLICY": "stage"}
        for k in list(os.environ):
            if k.startswith("STORYFORGE_THINKING_") and k != "STORYFORGE_THINKING_POLICY":
                env[k] = ""
        with patch.dict(os.environ, env, clear=False):
            self.assertEqual(dt.resolve_thinking("book_canon"), "enabled")
            self.assertEqual(dt.resolve_thinking("story_architect"), "enabled")
            self.assertEqual(dt.resolve_thinking("voice_director"), "enabled")
            self.assertEqual(dt.resolve_thinking("extract"), "disabled")
            self.assertEqual(dt.resolve_thinking("dialogue_playwright"), "disabled")
            with patch.dict(os.environ, {"STORYFORGE_THINKING_DIALOGUE_PLAYWRIGHT": "enabled"}):
                self.assertEqual(dt.resolve_thinking("dialogue_playwright"), "enabled")
        self.assertEqual(dt.resolve_thinking("book_canon", "disabled"), "disabled")

    def test_context_filtering_and_future_guard(self):
        canon = self.sample_canon()
        style = {"voice_family": "D3", "voice_subvariant": "D3-R", "voice_lock": "D3-R", "engine": "L1", "story_mode": "S2"}
        scene = {"scene_id": "S1", "cast": ["艾琳"], "beats": []}
        pctx = dt.playwright_context(canon, 1, scene, style, [])
        raw = json.dumps(pctx, ensure_ascii=False)
        self.assertIn("艾琳", raw)
        self.assertNotIn("玫瑰庄园的契约", raw)  # 未来秘密内容不传给台词编剧
        self.assertNotIn("北港暗门", raw)
        self.assertNotIn("圣铸铭文", raw)  # 后文才首现的词表
        self.assertIn("seed_001", {s.get("id") for s in pctx.get("visible_seed_surface", [])})

        guard = dt.build_future_guard(canon, 1, "雨夜，铜铃放在桌上。", {"must_hide": ["不得提前说出「玫瑰庄园的契约」"]})
        self.assertIn("玫瑰庄园的契约", guard["forbidden_terms"])
        self.assertIn("北港暗门", guard["forbidden_terms"])
        self.assertTrue(guard["arc_guards"])
        cards_ch1 = dt.voice_cards_for_scene(canon, [], ["艾琳"], 1, {"voice_family": "D3", "voice_lock": "D3"})
        self.assertNotIn("第5章后句子变短", json.dumps(cards_ch1, ensure_ascii=False))
        cards_ch5 = dt.voice_cards_for_scene(canon, [], ["艾琳"], 5, {"voice_family": "D3", "voice_lock": "D3"})
        self.assertIn("第5章后句子变短", json.dumps(cards_ch5, ensure_ascii=False))

        base_node = {"id": "n1", "type": "dialogue", "speaker": "艾琳", "text": "喝茶吗？", "intent": "缓和", "tactic": "试探",
                     "subtext": "我在观察你", "scene_id": "S1", "beat_id": "B1", "source_type": "adaptation"}
        leak = dict(base_node, text="她已经签了玫瑰庄园的契约。")
        issues = dt.run_dialogue_checks([leak], {"chapter_text": "雨夜，铜铃放在桌上。", "future_guard": guard, "style": style, "chapter_contract": {}, "scenes": [scene], "canon": canon})
        self.assertTrue(any(i["code"] == "FUTURE_LEAK" and i["severity"] == "error" for i in issues))

        # 当前章已经出现的词不算未来泄漏。
        guard2 = dt.build_future_guard(canon, 1, "今天他提到玫瑰庄园的契约，但大家都没在意。", {})
        self.assertNotIn("玫瑰庄园的契约", guard2["forbidden_terms"])
    def test_hard_and_soft_qa(self):
        canon = self.sample_canon()
        style = {"voice_family": "D3", "voice_lock": "D3"}
        nodes = [
            {"id": "n1", "type": "narration", "text": "雾很大。", "source_type": "adaptation"},
            {"id": "n2", "type": "narration", "text": "钟声响了。", "source_type": "adaptation"},
            {"id": "n3", "type": "dialogue", "speaker": "艾琳", "focus": "老周", "shot": "medium",
             "text": "掌柜，我现在非常难过，因为铜铃的秘密其实就是「" + "很长" * 30 + "」。", "source_type": "novel", "source_quote": "原文里根本没有这句话"},
            {"id": "c1", "type": "choice", "text": "怎么选", "choices": [{"text": "走", "targetId": "n1"}, {"text": "留", "targetId": "n1"}]},
        ]
        ctx = {"chapter_text": "原文很短，没有这些引用。", "style": style, "canon": canon,
               "chapter_contract": {"allowed_confession": []}, "scenes": [], "future_guard": {}}
        codes = {i["code"] for i in dt.run_dialogue_checks(nodes, ctx)}
        for expected in ("CONSEC_NARR", "DIALOGUE_OVER_60", "MULTI_FOCUS", "SOURCE_MISMATCH", "INVALID_CHOICE", "DIRECT_EMOTION", "VOICE_FLATTEN"):
            self.assertIn(expected, codes)

        # 深度字段自白：未授权时报错，授权后不报。
        cc = canon["characters"][0]
        deep_line = f"我真正需要的是{cc['need']}。"
        # 构造 text 直接包含完整 need 原句，避免长度凑词干扰。
        deep_line = f"其实，{cc['need']}。"
        deep_node = {"id": "d1", "type": "dialogue", "speaker": "艾琳", "text": deep_line, "intent": "坦白", "tactic": "坦白",
                     "subtext": "我卸下防备", "source_type": "adaptation"}
        base_ctx = {"chapter_text": "原文", "style": style, "canon": canon, "future_guard": {}, "scenes": []}
        unauthorized = dt.run_dialogue_checks([deep_node], {**base_ctx, "chapter_contract": {"allowed_confession": []}})
        authorized = dt.run_dialogue_checks([deep_node], {**base_ctx, "chapter_contract": {"allowed_confession": ["艾琳"]}})
        self.assertIn("DEEP_FIELD_LEAK", {i["code"] for i in unauthorized})
        self.assertNotIn("DEEP_FIELD_LEAK", {i["code"] for i in authorized})

        # 当前章真的包含 source_quote 时不误报 SOURCE_MISMATCH。
        quote_node = dict(deep_node, source_type="novel", source_quote="原文里的真实短句")
        ok_quote = dt.run_dialogue_checks([quote_node], {**base_ctx, "chapter_text": "开头。原文里的真实短句。结尾。", "chapter_contract": {"allowed_confession": ["艾琳"]}})
        self.assertNotIn("SOURCE_MISMATCH", {i["code"] for i in ok_quote})

    def test_voice_reviews_only_touch_flagged_and_keep_choices(self):
        nodes = [
            {"id": "a", "type": "dialogue", "speaker": "艾琳", "text": "旧句一", "source_type": "novel", "source_quote": "原文旧句"},
            {"id": "c", "type": "choice", "text": "怎么办", "choices": [{"text": "去", "targetId": "b"}, {"text": "留", "targetId": "d"}]},
            {"id": "b", "type": "dialogue", "speaker": "老周", "text": "好。"},
            {"id": "d", "type": "ending", "speaker": "", "text": "结束"},
        ]
        reviews = [
            {"node_id": "a", "verdict": "rewrite", "replacement": {"text": "我亲爱的先生，茶已经凉了。", "expression": "sad", "action": "放下茶碟"}},
            {"node_id": "c", "verdict": "delete", "replacement": {}},  # choice 节点绝不能删
            {"node_id": "b", "verdict": "delete", "replacement": {}},  # b 未列入 flagged_ids，不能删
        ]
        out, applied = dt.apply_voice_reviews(nodes, reviews, {"a", "c"}, "原文旧句")
        self.assertEqual(applied, 1)
        self.assertEqual([n["id"] for n in out], ["a", "c", "b", "d"])
        self.assertEqual(out[0]["text"], "我亲爱的先生，茶已经凉了。")
        self.assertEqual(out[0]["source_type"], "adaptation")
        self.assertEqual(out[0]["expression"], "sad")
        self.assertEqual(out[1]["choices"][0]["targetId"], "b")
        # 未改写的节点完全不变
        self.assertEqual(out[2], nodes[2])

        # 删除对话节点时，指向它的选项自动改接到下一个存活节点。
        out2, applied2 = dt.apply_voice_reviews(nodes, [{"node_id": "b", "verdict": "delete", "replacement": {}}], {"b"}, "")
        self.assertEqual(applied2, 1)
        self.assertEqual([n["id"] for n in out2], ["a", "c", "d"])
        self.assertEqual(out2[1]["choices"][0]["targetId"], "d")

    def test_generate_chapters_pipeline_boundaries(self):
        canon = self.sample_canon()
        chapters = [{"title": "第一章 雨夜来信", "text": "雨敲着窗。艾琳把信放下，说：“茶已经凉了。”铜铃在桌上响了一声。"}]
        style = {"preset_id": "P3", "preset_name": "西式古典", "voice_family": "D3", "voice_subvariant": "D3-R",
                 "voice_lock": "D3-R", "engine": "L1", "story_mode": "S2"}
        calls = []

        def fake_llm(role, system, user, temperature=0.2, **kwargs):
            calls.append((role, user, kwargs))
            if role == "story_architect":
                self.assertIn("未来约束", user)
                self.assertIn("Book Canon", user)  # Book Canon 相关部分
                return json.dumps({
                    "chapter_contract": {"chapter": 1, "title": "第一章 雨夜来信", "function": "试探信件去向",
                                         "must_reveal": ["艾琳在等一封信"], "must_hide": ["不得透露玫瑰庄园的契约"], "allowed_confession": []},
                    "scenes": [{
                        "scene_id": "S1", "location": "书房", "cast": ["艾琳", "老周"], "goal": "探听信件", "obstacle": "老周回避",
                        "turn": "铜铃响起",
                        "beats": [
                            {"beat_id": "B1", "function": "试探茶温", "carrier": "dialogue_intent", "conflict": "互相试探", "source_type": "novel", "source_quote": "茶已经凉了"},
                            {"beat_id": "B2", "function": "铜铃翻面", "carrier": "sound", "info_change": "有人来过", "conflict": "秘密将破", "source_type": "novel", "source_quote": "铜铃在桌上响了一声"},
                        ],
                    }],
                }, ensure_ascii=False)
            if role == "dialogue_playwright":
                # 台词编剧不应读到后文秘密原文 true_meaning / secret.content
                self.assertNotIn("玫瑰庄园的契约」交给了别人", user)
                return json.dumps({"nodes": [
                    {"id": "n1", "type": "dialogue", "speaker": "艾琳", "text": "（把茶杯推远）“我亲爱的先生，茶已经凉了。”",
                     "beat_id": "B1", "intent": "试探", "tactic": "暗示", "subtext": "我知道你来过", "expression": "neutral", "source_type": "novel", "source_quote": "茶已经凉了"},
                    {"id": "n2", "type": "dialogue", "speaker": "老周", "text": "空气仿佛凝固了，你为什么问我？",
                     "beat_id": "B2", "intent": "", "tactic": "反问", "subtext": "", "source_type": "adaptation"},
                    {"id": "e1", "type": "ending", "text": "铜铃又响了一声。", "beat_id": "B2", "source_type": "adaptation"},
                ]}, ensure_ascii=False)
            if role == "voice_director":
                payload = user.split("【待审节点（仅允许审阅这些 node_id）】", 1)[1].split("\n【任务】", 1)[0]
                flagged = json.loads(payload)
                target = next((n["id"] for n in flagged if "空气仿佛凝固" in (n.get("text") or "")), None)
                reviews = ([{"node_id": target, "verdict": "rewrite", "reason": "AI套话", "replacement": {"text": "雨大。先生没听见铃声？"}}]
                           if target else [])
                return json.dumps({"reviews": reviews}, ensure_ascii=False)
            if role == "continuity_auditor":
                return json.dumps({"issues": [{"severity": "warning", "kind": "seed_state", "node_id": "n1", "message": "铜铃伏笔需保持表面义", "suggested_fix": "保持暗示"}]}, ensure_ascii=False)
            raise AssertionError(f"unexpected role {role}")

        gc, reports = npipeline.generate_chapters(
            fake_llm, lambda raw, stage="": json.loads(raw), chapters, [0], chapters,
            [{"summary": "第一章"}], {"characters": []}, [{"name": "艾琳"}, {"name": "老周"}],
            "T1", {"scope": "first", "adaptation": "faithful"}, canon, style,
        )
        nodes = gc[0]["nodes"]
        first_dialogue = next(n for n in nodes if n.get("speaker") == "艾琳")
        self.assertEqual(first_dialogue["text"], "我亲爱的先生，茶已经凉了。")
        self.assertEqual(first_dialogue["action"], "把茶杯推远")
        self.assertEqual(first_dialogue["source_type"], "novel")
        rewritten = next((n for n in nodes if n.get("speaker") == "老周"), None)
        self.assertIsNotNone(rewritten)
        self.assertNotIn("空气仿佛凝固", rewritten["text"])
        self.assertTrue(any(i["code"] == "CONTINUITY_SEED_STATE" for i in reports[0]["issues"]))
        self.assertIn("chapterContract", gc[0])
        roles_called = {r for r, _, _ in calls}
        self.assertEqual(roles_called, {"story_architect", "dialogue_playwright", "voice_director", "continuity_auditor"})


    def test_call_llm_stage_params_and_fallback(self):
        import sys
        import types
        from backend import ai_pipeline

        requests, client_kwargs = [], []
        state = {"reject_thinking": False}

        class FakeBadRequest(Exception):
            status_code = 400

        def create(**kw):
            requests.append(kw)
            if state["reject_thinking"] and kw.get("extra_body", {}).get("thinking", {}).get("type") == "enabled":
                raise FakeBadRequest("thinking mode not supported on this endpoint")
            return types.SimpleNamespace(choices=[types.SimpleNamespace(message=types.SimpleNamespace(content='{"ok": 1}'))])

        def make_client(**kw):
            client_kwargs.append(kw)
            return types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=create)))

        fake_openai = types.ModuleType("openai")
        fake_openai.OpenAI = make_client
        env = {"DEEPSEEK_API_KEY": "test-key", "DEEPSEEK_THINKING": "auto", "STORYFORGE_THINKING_POLICY": "stage"}
        with patch.dict(sys.modules, {"openai": fake_openai}), patch.dict(os.environ, env):
            self.assertEqual(ai_pipeline.call_llm("book_architect", "s", "u", stage_key="book_canon"), '{"ok": 1}')
            self.assertEqual(requests[-1]["extra_body"]["thinking"]["type"], "enabled")
            self.assertEqual(requests[-1]["max_tokens"], 14000)
            self.assertEqual(client_kwargs[-1]["timeout"], 360.0)

            self.assertEqual(ai_pipeline.call_llm("story", "s", "u", stage_key="extract"), '{"ok": 1}')
            self.assertEqual(requests[-1]["extra_body"]["thinking"]["type"], "disabled")
            self.assertEqual(client_kwargs[-1]["timeout"], 240.0)

            state["reject_thinking"] = True
            self.assertEqual(ai_pipeline.call_llm("story_architect", "s", "u", stage_key="story_architect"), '{"ok": 1}')
            self.assertEqual(requests[-1]["extra_body"]["thinking"]["type"], "disabled")
            self.assertEqual(ai_pipeline.LLM_CALL_STATS[-1]["thinking"], "disabled")


if __name__ == "__main__":
    unittest.main()