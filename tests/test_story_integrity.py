import unittest
from backend.story_integrity import normalize_story, audit_story


class IntegrityTests(unittest.TestCase):
    def sample(self):
        return {
            "chapters": [{"title": "第一章", "nodes": [
                {"id": "n1", "type": "dialogue", "speaker": "拜姆", "text": "过来。", "source_type": "novel", "source_quote": "拜姆说：过来。"},
                {"id": "n2", "type": "choice", "text": "如何回应？", "choices": [
                    {"id": "c1", "text": "相信他", "targetId": "n3", "effects": {"setFlags": ["trust_baimu"]}},
                    {"id": "c2", "text": "保持警惕", "targetId": "n4", "effects": {"setFlags": ["suspect_baimu"]}},
                ]},
                {"id": "n3", "type": "dialogue", "speaker": "拜姆", "text": "我很高兴。", "conditions": {"requiresFlags": ["trust_baimu"]}},
                {"id": "n4", "type": "dialogue", "speaker": "拜姆", "text": "你还是老样子。", "conditions": {"requiresFlags": ["suspect_baimu"]}},
            ]}],
            "characters": [{"name": "拜姆", "relations": []}],
            "worldBible": {"locations": []}
        }

    def test_valid_branch_graph_and_source_quote(self):
        story = self.sample()
        normalize_story(story, [{"title": "第一章", "text": "拜姆说：过来。"}])
        report = audit_story(story, [{"title": "第一章", "text": "拜姆说：过来。"}])
        self.assertEqual(report["summary"]["source_quotes_verified"], 1)
        self.assertEqual(report["summary"]["errors"], 0)
        self.assertEqual(report["status"], "passed")

    def test_dangling_choice_is_error(self):
        story = self.sample()
        story["chapters"][0]["nodes"][1]["choices"][0]["targetId"] = "missing"
        normalize_story(story)
        report = audit_story(story)
        self.assertGreater(report["summary"]["errors"], 0)
        self.assertIn("INVALID_CHOICE_TARGET", {x["code"] for x in report["issues"]})

    def test_legacy_story_backfills_fields(self):
        story = {"chapters": [{"title": "旧章", "nodes": [{"id": "n1", "type": "choice", "choices": [{"text": "A", "targetId": "n2"}]}]}]}
        normalize_story(story)
        choice = story["chapters"][0]["nodes"][0]["choices"][0]
        self.assertEqual(choice["conditions"]["requiresFlags"], [])
        self.assertEqual(choice["effects"]["setFlags"], [])
        self.assertEqual(story["version"], 4)

    def test_cycle_is_reported(self):
        story = self.sample()
        story["chapters"][0]["nodes"][2]["choices"] = []
        story["chapters"][0]["nodes"][2]["type"] = "choice"
        story["chapters"][0]["nodes"][2]["choices"] = [{"text": "返回", "targetId": "n1"}, {"text": "继续", "targetId": "n4"}]
        normalize_story(story)
        report = audit_story(story)
        self.assertIn("POSSIBLE_BRANCH_CYCLE", {x["code"] for x in report["issues"]})

    def test_must_preserve_event_coverage(self):
        story = self.sample()
        story["chapters"][0]["plotOutline"] = {"events": [{"event_id": "E99", "must_preserve": True}]}
        normalize_story(story)
        report = audit_story(story)
        self.assertIn("MUST_PRESERVE_EVENT_NOT_MAPPED", {x["code"] for x in report["issues"]})


if __name__ == "__main__":
    unittest.main()
