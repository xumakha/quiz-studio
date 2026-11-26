import json
import tempfile
import time
import unittest
from unittest.mock import patch

from app import App
from content_types import sample_document
from test_codex_video import FakeCodex


class AppCodexTests(unittest.TestCase):
    def test_connect_generate_parallel_tabs_cancel_and_restore_conversation(self):
        with tempfile.TemporaryDirectory() as directory:
            host = App(data_dir=directory)
            host.withdraw()
            tab = host.active_tab
            errors = patch("app.messagebox.showerror")
            errors.start()
            try:
                def pump(condition, timeout=15):
                    deadline = time.monotonic() + timeout
                    while not condition() and time.monotonic() < deadline:
                        host.update()
                        time.sleep(0.01)
                    self.assertTrue(condition(), "Timed out waiting for AI task")

                self.assertTrue(tab.ai_panel.winfo_manager())
                with patch("chatgpt_ui.codex_video.login_status", return_value=(False, "Not logged in")):
                    window = tab.open_chatgpt()
                    self.assertEqual(window.title(), "Kết nối ChatGPT")
                    window.instructions.insert("1.0", "Giải thích bằng tiếng Việt.")
                    pump(lambda: "Chưa đăng nhập" in window.status_variable.get())
                    self.assertEqual(host.ai_store.list(), [])
                    window.connect_button.invoke()
                    pump(lambda: window.connect_button.cget("state") == "normal")
                    self.assertIn("Chưa đăng nhập", window.message_variable.get())
                    self.assertEqual(host.ai_store.list(), [])
                with patch("chatgpt_ui.codex_video.login_status", return_value=(True, "Logged in using ChatGPT")):
                    window.connect_button.invoke()
                    pump(lambda: not window.winfo_exists())
                conversation_id = tab.ai_conversation_id.get()
                self.assertTrue(conversation_id)
                # Reopening shows the saved instructions; editing them and connecting saves the change.
                with patch("chatgpt_ui.codex_video.login_status", return_value=(True, "Logged in using ChatGPT")):
                    window = tab.open_chatgpt()
                    self.assertEqual(window.instructions.get("1.0", "end-1c"), "Giải thích bằng tiếng Việt.")
                    window.instructions.delete("1.0", "end")
                    window.instructions.insert("1.0", "Quy tắc mới: đúng 3 câu.")
                    window.effort_variable.set("high")
                    window.connect_button.invoke()
                    pump(lambda: not window.winfo_exists())
                self.assertEqual(host.ai_store.get(conversation_id)["instructions"], "Quy tắc mới: đúng 3 câu.")
                self.assertEqual(len(host.ai_store.list()), 1)
                self.assertEqual(tab.ai_effort.get(), "high")
                window = tab.open_chatgpt()
                self.assertEqual(window.instructions.get("1.0", "end-1c"), "Quy tắc mới: đúng 3 câu.")
                window.destroy()
                self.assertEqual(tab.ai_model.get(), "gpt-6-luna")
                self.assertEqual(host.ai_store.get(conversation_id)["name"], "Một chút English")
                self.assertIn("Một chút English", tab.ai_summary.cget("text"))
                other = host.tabs[1]
                original = tab.content_editor.source()
                document = sample_document("multiple_choice")
                document["title"] = "AI generated title"
                document["caption"] = "Generated caption\n#quiz"
                tab.ai_prompt.set("Tạo 5 câu tiếng Anh")

                with FakeCodex(document, released=False) as codex:
                    self.assertTrue(tab.generate_ai_json())
                    self.assertFalse(tab.generate_ai_json())  # same tab is busy
                    host.select_tab(other)
                    self.assertFalse(tab.cancel.is_set())
                    # A second tab on the same conversation starts immediately.
                    other.ai_conversation_id.set(conversation_id)
                    other.ai_prompt.set("Khác")
                    with patch("app.messagebox.showinfo") as info:
                        self.assertTrue(other.generate_ai_json())
                        info.assert_not_called()
                    pump(lambda: len(codex.processes) == 2)
                    for process in codex.processes:
                        self.assertIn("selected_mode: auto", process.stdin.data.decode("utf-8"))
                    codex.release.set()
                    pump(lambda: not tab.busy and not other.busy)
                host.select_tab(tab)
                self.assertEqual(json.loads(tab.content_editor.source()), document)
                self.assertTrue(tab.rows and tab.preview_image and tab.dirty)
                tab.text.edit_undo()
                self.assertEqual(tab.content_editor.source(), original)
                tab.validate()
                self.assertEqual(len(host.ai_store.turns(conversation_id)), 2)

                # A tab showing ABCD can generate a different format immediately.
                with FakeCodex(sample_document("fill_blank")):
                    tab.ai_prompt.set("video tiếp theo dạng điền từ")
                    self.assertTrue(tab.generate_ai_json())
                    pump(lambda: not tab.busy)
                self.assertEqual(tab.content_editor.mode, "fill_blank")
                self.assertEqual(json.loads(tab.content_editor.source())["mode"], "fill_blank")
                tab.content_editor.write(original)
                tab.ai_prompt.set("Tạo 5 câu tiếng Anh")

                with FakeCodex(None, code=1, log="not logged in"):
                    self.assertTrue(tab.generate_ai_json())
                    pump(lambda: not tab.busy)
                self.assertEqual(tab.content_editor.source(), original)
                self.assertIn("đăng nhập", tab.status.cget("text"))
                self.assertTrue(str(tab.fill_json_button.cget("state")) == "normal")

                # A result arriving after a new manual edit must remain in history.
                with FakeCodex(document, released=False) as codex:
                    self.assertTrue(tab.generate_ai_json())
                    tab.text.insert("end", " ")
                    edited = tab.content_editor.source()
                    codex.release.set()
                    pump(lambda: not tab.busy)
                self.assertEqual(tab.content_editor.source(), edited)
                self.assertIn("Nạp JSON gần nhất", tab.status.cget("text"))

                before = len(host.ai_store.turns(conversation_id))
                with FakeCodex(document, released=False) as codex:
                    self.assertTrue(tab.generate_ai_json())
                    pump(lambda: len(codex.processes) == 1)
                    tab.cancel_job()
                    pump(lambda: not tab.busy)
                    self.assertTrue(codex.processes[0].killed)
                self.assertEqual(tab.content_editor.source(), edited)
                self.assertEqual(len(host.ai_store.turns(conversation_id)), before)
                tab.mark_clean()
                other.mark_clean()
            finally:
                host.close()
                errors.stop()
            host = App(data_dir=directory)
            host.withdraw()
            try:
                self.assertEqual(host.active_tab.ai_conversation_id.get(), conversation_id)
                self.assertEqual(host.active_tab.ai_prompt.get(), "Tạo 5 câu tiếng Anh")
                self.assertEqual(len(host.ai_store.turns(conversation_id)), before)
            finally:
                host.close()

    def test_each_tab_keeps_its_own_prompt(self):
        with tempfile.TemporaryDirectory() as directory:
            host = App(data_dir=directory)
            host.withdraw()
            first = host.active_tab
            try:
                def pump(condition, timeout=15):
                    deadline = time.monotonic() + timeout
                    while not condition() and time.monotonic() < deadline:
                        host.update()
                        time.sleep(0.01)
                    self.assertTrue(condition(), "Timed out")

                def save_prompt(tab, text):
                    with patch("chatgpt_ui.codex_video.login_status", return_value=(True, "ok")):
                        window = tab.open_chatgpt()
                        window.instructions.delete("1.0", "end")
                        window.instructions.insert("1.0", text)
                        window.connect_button.invoke()
                        pump(lambda: not window.winfo_exists())

                save_prompt(first, "Prompt của tab 1")
                second = host.tabs[1]
                save_prompt(second, "Prompt của tab 2")
                self.assertEqual(len({first.ai_conversation_id.get(), second.ai_conversation_id.get()}), 2)
                self.assertEqual(host.ai_store.get(first.ai_conversation_id.get())["instructions"], "Prompt của tab 1")
                # Editing tab 2 again, and opening a tab without a prompt, never touches tab 1.
                save_prompt(second, "Tab 2 đã đổi")
                third = host.tabs[2]
                with patch("chatgpt_ui.codex_video.login_status", return_value=(True, "ok")):
                    window = third.open_chatgpt()
                    self.assertEqual(window.instructions.get("1.0", "end-1c"), "")
                    window.destroy()
                self.assertEqual(host.ai_store.get(first.ai_conversation_id.get())["instructions"], "Prompt của tab 1")
                self.assertEqual(host.ai_store.get(second.ai_conversation_id.get())["instructions"], "Tab 2 đã đổi")
                self.assertEqual(third.ai_conversation_id.get(), "")
                # A new tab starts with a copy of the selected tab's prompt, not a shared conversation.
                host.select_tab(first)
                added = host.new_tab()
                self.assertNotEqual(added.ai_conversation_id.get(), first.ai_conversation_id.get())
                self.assertEqual(host.ai_store.get(added.ai_conversation_id.get())["instructions"], "Prompt của tab 1")
                save_prompt(added, "Tab mới đổi")
                self.assertEqual(host.ai_store.get(first.ai_conversation_id.get())["instructions"], "Prompt của tab 1")
                # Tabs that were saved sharing one conversation are split when the app opens.
                shared = first.ai_conversation_id.get()
                third.ai_conversation_id.set(shared)
                for tab in host.tabs:
                    tab.mark_clean()
                host.close()
                host = App(data_dir=directory)
                host.withdraw()
                ids = [tab.ai_conversation_id.get() for tab in host.tabs if tab.ai_conversation_id.get()]
                self.assertEqual(len(ids), len(set(ids)))
                self.assertEqual(host.ai_store.get(host.tabs[0].ai_conversation_id.get())["instructions"], "Prompt của tab 1")
                self.assertEqual(host.ai_store.get(host.tabs[2].ai_conversation_id.get())["instructions"], "Prompt của tab 1")
                self.assertNotEqual(host.tabs[0].ai_conversation_id.get(), host.tabs[2].ai_conversation_id.get())
            finally:
                for tab in host.tabs:
                    tab.mark_clean()
                host.close()


if __name__ == "__main__":
    unittest.main()
