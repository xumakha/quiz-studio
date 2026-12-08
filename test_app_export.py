"""Saved tab folders route exports by date without prompting or overwriting."""
import tempfile
import threading
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from app import App
from engine import Renderer
from preferences import UserSettingsStore


class ExportFolderTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.host = App(data_dir=self.root / "data")
        self.host.withdraw()
        self.errors_patch = patch("app.messagebox.showerror")
        self.errors = self.errors_patch.start()

    def tearDown(self):
        self.host.close()
        self.errors_patch.stop()
        self.directory.cleanup()

    def pump_until(self, predicate):
        deadline = time.monotonic() + 10
        while not predicate() and time.monotonic() < deadline:
            self.host.update()
            time.sleep(0.01)
        self.assertTrue(predicate(), "Export did not finish")

    @staticmethod
    def render(renderer, title, rows, output):
        Path(output).write_bytes(b"completed video")
        renderer.duration = 3

    def test_folder_picker_saves_each_tab_immediately_and_survives_restart(self):
        folders = {}
        for tab in self.host.tabs:
            folder = self.root / f"Thư mục video {tab.profile_id}"
            folder.mkdir()
            with patch("app.filedialog.askdirectory", return_value=str(folder)) as picker:
                tab.choose_export_folder_button.invoke()
            picker.assert_called_once()
            self.assertEqual(picker.call_args.kwargs["parent"], self.host)
            self.assertEqual(tab.export_folder.get(), str(folder.resolve()))
            saved = UserSettingsStore(self.host.data_dir, config_dir=tab.user_store.config.parent).load()
            self.assertEqual(saved["export_folder"], str(folder.resolve()))
            folders[tab.profile_id] = str(folder.resolve())
        self.host.rename_tab(self.host.tabs[1], "Easy Prep mới")
        self.host.close()
        self.host = App(data_dir=self.root / "data")
        self.host.withdraw()
        for tab in self.host.tabs:
            self.assertEqual(tab.export_folder.get(), folders[tab.profile_id])
            self.assertEqual(tab.export_folder_entry.get(), folders[tab.profile_id])
        self.errors.assert_not_called()

    def test_cancel_and_save_failure_keep_previous_folder(self):
        tab = self.host.tabs[1]
        original = self.root / "original"
        original.mkdir()
        with patch("app.filedialog.askdirectory", return_value=str(original)):
            tab.choose_export_folder()
        before = tab.user_store.config.read_bytes()
        with patch("app.filedialog.askdirectory", return_value="") as picker:
            tab.choose_export_folder()
        self.assertEqual(picker.call_args.kwargs["initialdir"], str(original.resolve()))
        with patch("app.filedialog.askdirectory", return_value=str(self.root / "new")), \
             patch.object(tab.user_store, "save", side_effect=OSError("disk full")):
            tab.choose_export_folder()
        self.assertEqual(tab.export_folder.get(), str(original.resolve()))
        self.assertEqual(tab.user_store.config.read_bytes(), before)
        self.assertEqual(self.host.tabs[0].export_folder.get(), "")
        self.errors.assert_called_once()

    def test_exports_reuse_daily_folder_and_switch_to_the_next_day(self):
        tab = self.host.tabs[1]
        folder = self.root / "Easy Prep videos"
        tab.export_folder.set(str(folder))
        moments = [datetime(2026, 12, 8, 23, 59, 58), datetime(2026, 12, 8, 23, 59, 59),
                   datetime(2026, 12, 9, 0, 0, 0)]
        (folder / "8-12").mkdir(parents=True)
        previous = folder / "8-12" / "previous.mp4"
        previous.write_bytes(b"previous video")
        with patch("app.datetime") as clock, \
             patch.object(Renderer, "render", self.render), \
             patch("app.filedialog.asksaveasfilename") as save_dialog, \
             patch("app.filedialog.askdirectory") as folder_dialog:
            for moment in moments:
                clock.now.return_value = moment
                tab.export()
                self.pump_until(lambda: not tab.busy)
                expected = folder / f"{moment.day}-{moment.month}" / (
                    moment.strftime("%d-%m-%Y-%Hh%M%S") + f"-tab-{tab.number}.mp4")
                self.assertEqual(tab.last_output, expected.resolve())
                self.assertEqual(expected.read_bytes(), b"completed video")
            save_dialog.assert_not_called()
            folder_dialog.assert_not_called()
        self.assertEqual(previous.read_bytes(), b"previous video")
        self.assertEqual(len(list((folder / "8-12").glob("*.mp4"))), 3)
        records = self.host.history_store.load()
        self.assertEqual(len(records), 3)
        self.assertTrue(all(Path(record["output_path"]).is_file() for record in records))
        self.errors.assert_not_called()

    def test_automatic_exports_use_separate_folders_in_parallel(self):
        first, second = self.host.tabs[:2]
        started = [threading.Event(), threading.Event()]
        release = threading.Event()
        for tab in (first, second):
            tab.export_folder.set(str(self.root / tab.profile_id))

        def render(renderer, title, rows, output):
            index = 0 if first.profile_id in Path(output).parts else 1
            started[index].set()
            release.wait(8)
            self.render(renderer, title, rows, output)

        try:
            with patch.object(Renderer, "render", render), \
                 patch("app.filedialog.asksaveasfilename") as save_dialog:
                first.export()
                second.export()
                self.pump_until(lambda: all(event.is_set() for event in started))
                self.assertEqual(len(self.host.output_owners), 2)
                # Changing a folder during render only affects the next export.
                first.export_folder.set(str(self.root / "new folder"))
                release.set()
                self.pump_until(lambda: not first.busy and not second.busy)
                save_dialog.assert_not_called()
            for tab in (first, second):
                self.assertEqual(tab.last_output.parent.parent, self.root / tab.profile_id)
            self.assertEqual(self.host.output_owners, {})
            self.errors.assert_not_called()
        finally:
            release.set()

    def test_existing_and_reserved_names_get_a_new_suffix(self):
        tab, other = self.host.tabs[:2]
        folder = self.root / "exports"
        tab.export_folder.set(str(folder))
        daily = folder / "8-12"
        daily.mkdir(parents=True)
        filename = f"08-12-2026-09h1011-tab-{tab.number}"
        previous = daily / f"{filename}.mp4"
        previous.write_bytes(b"keep original")
        reserved = daily / f"{filename}-2.mp4"
        self.assertTrue(self.host.reserve_output(other, reserved))
        try:
            with patch("app.datetime") as clock, patch.object(Renderer, "render", self.render):
                clock.now.return_value = datetime(2026, 12, 8, 9, 10, 11)
                for suffix in (3, 4):
                    tab.export()
                    self.pump_until(lambda: not tab.busy)
                    self.assertEqual(tab.last_output, daily / f"{filename}-{suffix}.mp4")
        finally:
            self.host.release_output(other)
        self.assertEqual(previous.read_bytes(), b"keep original")
        self.assertFalse(reserved.exists())
        self.errors.assert_not_called()

    def test_invalid_folder_stops_before_starting_render(self):
        tab = self.host.tabs[1]
        invalid = self.root / "file.mp4"
        invalid.write_bytes(b"existing file")
        for folder in (invalid, self.root / "has daily file"):
            with self.subTest(folder=folder):
                if folder != invalid:
                    folder.mkdir()
                    (folder / "8-12").write_bytes(b"existing daily file")
                tab.export_folder.set(str(folder))
                with patch("app.datetime") as clock, patch.object(Renderer, "render") as render:
                    clock.now.return_value = datetime(2026, 12, 8)
                    tab.export()
                    render.assert_not_called()
                self.assertFalse(tab.busy)
                self.assertEqual(self.host.output_owners, {})
        self.assertEqual(self.host.history_store.load(), [])
        self.assertEqual(self.errors.call_count, 2)
        self.assertEqual(invalid.read_bytes(), b"existing file")


if __name__ == "__main__":
    unittest.main()
