"""Exercise the on-disk cache without contacting a model."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import run_eval


class CacheTests(unittest.TestCase):
    def test_same_id_with_changed_prompt_or_history_needs_new_texts(self):
        with tempfile.TemporaryDirectory() as directory:
            item = {"id": 1, "prompt": "Ask if Friday works.", "history_file": "case.json"}
            write = Mock(return_value="Example")
            judge = Mock(return_value=run_eval.Violations(violations=[]))
            ctx = dict(out=Path(directory), model="test", judge_model="test", write=write,
                       judge=judge, systems={"before": "draft", "after": "edit"},
                       write_keys={"before": "a", "after": "b"}, check_key="c",
                       checks=[dict(id=1, rule="Rule", violation="Yes", not_a_violation="No")])
            with patch.object(run_eval, "SOURCES", Path(directory)):
                source = Path(directory) / "case.json"
                source.write_text('{"messages":[{"role":"user","content":"Ask Sam."}]}')
                run_eval.run_one_item(item, ctx)
                run_eval.run_one_item(item, ctx)
                self.assertEqual(write.call_count, 2)
                item["prompt"] = "Confirm Friday."
                self.assertEqual(run_eval.run_one_item(item, ctx)["prompt"], item["prompt"])
                self.assertEqual(write.call_count, 4)
                source.write_text('{"messages":[{"role":"user","content":"Ask Lee."}]}')
                run_eval.run_one_item(item, ctx)
                self.assertEqual(write.call_count, 6)
                self.assertEqual(judge.call_count, 6)
                ctx["check_key"] = "updated rubric"
                run_eval.run_one_item(item, ctx)
                self.assertEqual(write.call_count, 6)
                self.assertEqual(judge.call_count, 8)

                # Legacy prompt-only rows already contain their full writer input.
                item.pop("history_file")
                row = run_eval.run_one_item(item, ctx)
                row.pop("input_key")
                (Path(directory) / "1.json").write_text(json.dumps(row))
                run_eval.run_one_item(item, ctx)
                self.assertEqual(write.call_count, 8)
