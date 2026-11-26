import json
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import codex_video
from codex_video import ConversationStore, generate_video, output_schema
from content_types import REGISTRY, sample_document
from engine import Cancelled


class FakeStdin:
    def __init__(self):
        self.data = b""

    def write(self, data):
        self.data += data

    def close(self):
        pass


class FakeProcess:
    """Stands in for `codex exec`: writes the -o file once released, like the real CLI."""

    def __init__(self, args, document, code, log, release):
        self.args, self.document, self.code, self.log, self.release = args, document, code, log, release
        self.stdin, self.pid, self.returncode, self.killed = FakeStdin(), 1, None, False

    def option(self, flag):
        return self.args[self.args.index(flag) + 1]

    def poll(self):
        if self.killed:
            return -9
        if self.returncode is None and self.release.is_set():
            self.returncode = self.code
            if self.document is not None:
                Path(self.option("-o")).write_text(json.dumps(self.document), encoding="utf-8")
        return self.returncode

    def kill(self):
        self.killed = True


class FakeCodex:
    def __init__(self, document=None, code=0, log="", released=True):
        self.document, self.code, self.log = document, code, log
        self.release = threading.Event()
        if released:
            self.release.set()
        self.processes = []
        self.patches = [patch("codex_video.find_codex", return_value="codex"),
                        patch("codex_video._popen", side_effect=self.spawn),
                        patch("codex_video._kill_tree", side_effect=self.kill)]

    def spawn(self, args, **kwargs):
        # Mirror the CLI: failure text goes to the stdout log file handed to Popen.
        kwargs["stdout"].write(self.log.encode("utf-8"))
        kwargs["stdout"].flush()
        process = FakeProcess(args, self.document, self.code, self.log, self.release)
        self.processes.append(process)
        return process

    def kill(self, process):
        process.kill()

    def __enter__(self):
        for item in self.patches:
            item.start()
        return self

    def __exit__(self, *exc):
        for item in self.patches:
            item.stop()


class CodexVideoTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.store = ConversationStore(self.directory.name)
        self.conversation = self.store.create("English", "Giải thích tiếng Việt, không lặp câu đã tạo.")
        self.cancel = threading.Event()

    def generate(self, mode="multiple_choice", prompt="Tạo 5 câu", **kwargs):
        return generate_video(self.store, self.conversation["id"], "gpt-6-luna", prompt, mode, "English", self.cancel, **kwargs)

    def test_strict_schemas_cover_every_video_type(self):
        def walk(value):
            if isinstance(value, dict):
                if value.get("type") == "object":
                    self.assertFalse(value["additionalProperties"])
                    self.assertEqual(set(value["required"]), set(value["properties"]))
                for child in value.values():
                    walk(child)
            elif isinstance(value, list):
                for child in value:
                    walk(child)
        for mode in (*REGISTRY, "mixed", "auto"):
            with self.subTest(mode=mode):
                schema = output_schema(mode)
                walk(schema)
                self.assertEqual(schema["properties"]["mode"]["enum"], list(REGISTRY) if mode == "auto" else [mode])
                self.assertEqual(schema["properties"]["items"]["minItems"], 1)

    def test_auto_accepts_mode_changes_and_replays_content_for_rotation_and_edits(self):
        previous = sample_document("multiple_choice")
        self.store.append(self.conversation["id"], "video tiếp theo", json.dumps(previous), "test")
        for mode, request in (("fill_blank", "video tiếp theo"),
                              ("true_false", "Video tiếp theo dạng đúng sai"),
                              ("guess_word", "không ABCD, đoán từ"),
                              ("multiple_choice", "video mới cùng dạng vừa rồi")):
            with self.subTest(mode=mode), FakeCodex(sample_document(mode)) as codex:
                document = json.loads(self.generate("auto", request))
                self.assertEqual(document["mode"], mode)
                sent = codex.processes[0].stdin.data.decode("utf-8")
                self.assertIn("selected_mode: auto", sent)
                self.assertIn("exclude the latest recent_video", sent)
                self.assertIn(previous["items"][0]["question"], sent)
                self.assertIn('"mode": "multiple_choice"', sent)
                self.assertIn("caption in the root caption string", sent)

    def test_schema_includes_prompt_fields_and_true_false_shapes(self):
        blank = output_schema("fill_blank")["properties"]["items"]["items"]["properties"]
        self.assertIn("prompt", blank)
        self.assertIn("completed_sentence", blank)
        self.assertIn("thinking_seconds", blank)
        variants = output_schema("true_false")["properties"]["items"]["items"]["anyOf"]
        self.assertEqual(variants[0]["properties"]["answer"]["enum"], [True])
        self.assertNotIn("correction", variants[0]["properties"])
        self.assertEqual(variants[1]["properties"]["answer"]["enum"], [False])
        self.assertIn("correction", variants[1]["required"])
        for kind in REGISTRY:
            document = codex_video.generation_sample(kind)
            codex_video.parse_questions(json.dumps(document))

    def test_generation_all_types_persists_and_sends_context_through_stdin(self):
        for mode in (*REGISTRY, "mixed"):
            document = sample_document(mode)
            document["caption"] = "Caption\n#English"
            document["title"] = f"Tiêu đề {mode}"
            with self.subTest(mode=mode), FakeCodex(document) as codex:
                self.assertEqual(json.loads(self.generate(mode)), document)
                process = codex.processes[0]
                args = process.args
                for flag in ("--ephemeral", "--ignore-user-config", "--ignore-rules", "--output-schema", "-o"):
                    self.assertIn(flag, args)
                self.assertEqual(args[args.index("-s") + 1], "read-only")
                self.assertEqual(args[args.index("-m") + 1], "gpt-6-luna")
                self.assertEqual(args[-1], "-")
                sent = process.stdin.data.decode("utf-8")
                self.assertIn("Tạo 5 câu", sent)
                self.assertIn("không lặp", sent)
        turns = ConversationStore(self.directory.name).turns(self.conversation["id"])
        self.assertEqual(len(turns), len(REGISTRY) + 1)
        with FakeCodex(sample_document("listening")) as codex:
            self.generate("listening", "Tạo thêm")
            sent = codex.processes[0].stdin.data.decode("utf-8")
            self.assertIn("Tiêu đề mixed", sent)
            self.assertNotIn("Tiêu đề multiple_choice", sent)  # only the last turns are replayed
            self.assertIn("Yêu cầu hiện tại: Tạo thêm", sent)

    def test_standing_instructions_are_prominent_and_effort_is_passed(self):
        self.store.update(self.conversation["id"], "English 2", "LUÔN dùng đúng 3 lựa chọn." + chr(10) + "Không emoji.")
        self.assertEqual(self.store.get(self.conversation["id"])["name"], "English 2")
        with FakeCodex(sample_document("multiple_choice")) as codex:
            self.generate(effort="high")
            process = codex.processes[0]
            sent = process.stdin.data.decode("utf-8")
            self.assertIn("model_reasoning_effort=high", process.args)
            self.assertIn(chr(10).join(["=== STANDING INSTRUCTIONS (follow exactly) ===",
                                        "LUÔN dùng đúng 3 lựa chọn.", "Không emoji.", "=== END"]), sent)
            self.assertLess(sent.index("highest priority"), sent.index("STANDING INSTRUCTIONS (follow"))
            self.assertLess(sent.index("STANDING INSTRUCTIONS (follow"), sent.index("Yêu cầu hiện tại"))
            self.assertIn("obeys every point", sent)
        with self.assertRaises(ValueError):
            self.store.update(self.conversation["id"], " ", "x")
        empty = self.store.create("Trống")
        self.assertNotIn("STANDING INSTRUCTIONS", codex_video.build_prompt(self.store, empty["id"], "x", "multiple_choice", "t"))

    def test_failures_do_not_commit_turns(self):
        wrong_mode = sample_document("listening")
        invalid = {"title": "Broken", "questions": []}
        cases = [
            (FakeCodex(None, code=1, log="ERROR: not logged in"), "đăng nhập"),
            (FakeCodex(None, code=1, log="usage limit reached"), "hạn mức"),
            (FakeCodex(None, code=1, log="boom"), "mã 1"),
            (FakeCodex(None), "không trả nội dung"),
            (FakeCodex(invalid), "chưa hợp lệ"),
            (FakeCodex(wrong_mode), "không khớp"),
        ]
        for codex, expected in cases:
            with self.subTest(expected=expected), codex:
                with self.assertRaisesRegex(ValueError, expected):
                    self.generate()
            self.assertEqual(self.store.turns(self.conversation["id"]), [])

    def test_cancel_and_timeout_kill_the_process(self):
        with FakeCodex(sample_document("multiple_choice"), released=False) as codex:
            threading.Timer(0.4, self.cancel.set).start()
            with self.assertRaises(Cancelled):
                self.generate()
            self.assertTrue(codex.processes[0].killed)
        self.cancel.clear()
        with FakeCodex(sample_document("multiple_choice"), released=False) as codex:
            with self.assertRaisesRegex(ValueError, "quá lâu"):
                self.generate(timeout=0.5)
            self.assertTrue(codex.processes[0].killed)
        self.cancel.set()
        with FakeCodex(sample_document("multiple_choice")) as codex, self.assertRaises(Cancelled):
            self.generate()
        self.assertEqual(codex.processes, [])
        self.cancel.clear()

        class CancelAtEnd(FakeProcess):
            def poll(self):
                result = super().poll()
                if result is not None:
                    test.cancel.set()
                return result

        test = self
        with FakeCodex(sample_document("multiple_choice")) as codex:
            with patch("codex_video._popen", side_effect=lambda args, **kw: CancelAtEnd(args, codex.document, 0, "", codex.release)):
                with self.assertRaises(Cancelled):
                    self.generate()
        self.assertEqual(self.store.turns(self.conversation["id"]), [])

    def test_same_conversation_can_generate_in_parallel(self):
        results, errors = [], []
        with FakeCodex(sample_document("multiple_choice"), released=False) as codex:
            def run(index):
                try:
                    results.append(self.generate(prompt=f"Yêu cầu {index}"))
                except Exception as error:
                    errors.append(error)
            threads = [threading.Thread(target=run, args=(index,)) for index in range(3)]
            for thread in threads:
                thread.start()
            while len(codex.processes) < 3:  # all three run at once before any finishes
                threading.Event().wait(0.02)
            codex.release.set()
            for thread in threads:
                thread.join(10)
        self.assertEqual(errors, [])
        self.assertEqual(len(results), 3)
        self.assertEqual(len(self.store.turns(self.conversation["id"])), 3)

    def test_missing_codex_and_login_status(self):
        with patch("codex_video.shutil.which", return_value=None), patch.dict("os.environ", {"APPDATA": ""}):
            with self.assertRaisesRegex(ValueError, "npm install -g @openai/codex"):
                codex_video.find_codex()
        done = subprocess.CompletedProcess([], 0, stdout="Logged in using ChatGPT\n", stderr="")
        with patch("codex_video.find_codex", return_value="codex"), patch("codex_video.subprocess.run", return_value=done):
            self.assertEqual(codex_video.login_status(), (True, "Logged in using ChatGPT"))
        out = subprocess.CompletedProcess([], 1, stdout="", stderr="Not logged in")
        with patch("codex_video.find_codex", return_value="codex"), patch("codex_video.subprocess.run", return_value=out):
            self.assertEqual(codex_video.login_status(), (False, "Not logged in"))

    def test_conversations_are_independent(self):
        second = self.store.create("DMV")
        with FakeCodex(sample_document("multiple_choice")):
            self.generate()
        self.assertEqual(self.store.turns(second["id"]), [])


if __name__ == "__main__":
    unittest.main()
