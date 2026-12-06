"""The window, driven with a fake machine. Skipped where Tk or a display isn't available."""

import gc
import os
import tempfile
import time
import unittest
from unittest import mock

# ONE Tk window for all the tests, cleared between them: Tk 9.1 on macOS hangs or crashes when a program
# opens a new Tk window after closing one, and opening only one is better practice anyway.
try:
    import tkinter as tk
    _ROOT = tk.Tk()
    HAVE_TK = True
except Exception:  # no Tk in this Python, or no display
    _ROOT = None
    HAVE_TK = False

from machine_files import look, protocol
from machine_files import settings as st

MACHINE_A = {"ip": "10.0.0.5", "mac": "AA:AA:AA:AA:AA:01", "model": "1201plus", "firmware": "JD1"}
MACHINE_B = {"ip": "10.0.0.9", "mac": "AA:AA:AA:AA:AA:02", "model": "1501ultra", "firmware": "HH1"}


class FakeMachines:
    def __init__(self, found):
        self.found = found
        self.files = {m["ip"]: [] for m in found}
        self.sent = []
        self.stored = {}

    def discover_machines(self):
        return list(self.found)

    def find_machines(self, progress=None):
        return self.discover_machines()

    def list_machine_dir(self, ip):
        return list(self.files.setdefault(ip, []))

    def send_design_to_machine(self, ip, name, data):
        self.sent.append((ip, name, data))
        listing = self.files.setdefault(ip, [])
        stored = f"{name.rsplit('.', 1)[0]}.{len(listing) + 1:03d}"
        listing.append({"name": stored, "size": len(data)})
        self.stored[stored] = self.convert(data, name)

    stored_reads = 0

    def convert(self, data, name):
        """What the machine keeps: a real design comes back re-encoded as .DSB; anything else as-is."""
        from tests.designs import SAMPLE, make_dsb
        return make_dsb(SAMPLE, machine_style=True) if data.startswith(b"LA:") else data

    def download_file(self, ip, stored):
        self.stored_reads += 1
        if stored in self.stored:
            return {"bytes": self.stored[stored], "ext": "DSB"}
        if stored.startswith("BROKEN"):
            raise RuntimeError(f"The machine refused to send “{stored}”.")
        return {"bytes": b"LA:" + stored.encode(), "ext": "DSB"}


@unittest.skipUnless(HAVE_TK, "Tk or a display isn't available")
class AppTests(unittest.TestCase):
    def setUp(self):
        from machine_files import app as app_mod
        self.app_mod = app_mod
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = os.path.join(self.tmp.name, "designs")
        os.mkdir(self.folder)
        for n in ("LOGO.DST", "CAP.dsb", "readme.txt"):
            with open(os.path.join(self.folder, n), "wb") as fh:
                fh.write(b"x" * 1500)
        # CAP is the newer, so the folder's default order (newest first) is CAP, LOGO.
        os.utime(os.path.join(self.folder, "CAP.dsb"), (1_700_000_100, 1_700_000_100))
        os.utime(os.path.join(self.folder, "LOGO.DST"), (1_700_000_000, 1_700_000_000))
        self.settings_file = os.path.join(self.tmp.name, "settings.json")
        self.root = _ROOT
        self.apps = []
        self.hide_window()
        self.block_dialogs()

    def block_dialogs(self):
        """No test may open a real message box: it would sit waiting for someone to click it. A test
        that cares about one mocks it again; one that doesn't expect any fails if it gets one."""
        from machine_files import app as app_mod
        self.dialogs = []
        for name in ("showinfo", "showwarning", "showerror", "askyesno"):
            patch = mock.patch.object(app_mod.messagebox, name,
                                      side_effect=lambda *a, _n=name, **k: self.dialogs.append((_n, a)))
            patch.start()
            self.addCleanup(patch.stop)

    def tearDown(self):
        self.assertEqual(self.dialogs, [], "a message box the test didn't expect")
        self.close_window()
        self.tmp.cleanup()

    def hide_window(self):
        """Keep test windows out of sight. Tk 9.1 on macOS crashes (inside Tk, showRootWindow) when a
        withdrawn window is updated, so there the window is left up and moved off-screen instead."""
        if tk.TkVersion >= 9 and self.root.tk.call("tk", "windowingsystem") == "aqua":
            self.root.geometry("+-3000+-3000")
        else:
            self.root.withdraw()

    def close_window(self):
        """Close the app (its timers and work), clear the shared window, then free what's left here on the Tk
        thread: left for later, the garbage collector can free Tk objects on a worker thread, which aborts
        the process (Tcl_AsyncDelete)."""
        for app in self.apps:
            app.close()
        self.apps = []
        for widget in self.root.winfo_children():
            widget.destroy()
        self.root.unbind("<Destroy>")
        self.root.update_idletasks()
        gc.collect()

    def make(self, fake, **kw):
        app = self.app_mod.App(self.root, settings_file=self.settings_file, proto=fake, **kw)
        self.apps.append(app)
        self.settle(app)
        return app

    def settle(self, app, timeout=5):
        end = time.time() + timeout
        while time.time() < end:
            self.root.update()
            if not app.busy and app._events.empty():
                self.root.update()
                if not app.busy:
                    return
            time.sleep(0.02)
        self.fail("the window stayed busy")

    def enabled(self, btn):
        return not btn.instate(["disabled"])

    def test_scan_lists_machines_and_buttons_follow_state(self):
        fake = FakeMachines([MACHINE_A, MACHINE_B])
        fake.files[MACHINE_A["ip"]] = [{"name": "LOGO.004"}, {"name": "OLD.002"}]
        app = self.make(fake)
        self.assertEqual(list(app.machine_combo["values"]),
                         ["1201plus — 10.0.0.5", "1501ultra — 10.0.0.9"])
        self.assertEqual([app.machine_tree.item(i)["values"][:2] for i in app.machine_tree.get_children()],
                         [[4, "LOGO"], [2, "OLD"]])
        # No folder yet: nothing can come from the machine; nothing in the folder to send.
        self.assertFalse(self.enabled(app.btn_all_from))
        self.assertFalse(self.enabled(app.btn_all_to))

        app.folder_var.set(self.folder)
        app.load_folder()
        self.assertEqual(app.local_files, ["CAP.dsb", "LOGO.DST"])
        self.assertTrue(self.enabled(app.btn_all_from))
        self.assertTrue(self.enabled(app.btn_all_to))
        self.assertFalse(self.enabled(app.btn_sel_to))
        self.assertFalse(self.enabled(app.btn_sel_from))
        app.local_tree.selection_set("0")
        self.root.update()
        self.assertTrue(self.enabled(app.btn_sel_to))

    def names_shown(self, app):
        """The file rows of the left list (folder rows are "dir:<name>")."""
        return [app.local_tree.item(i)["text"] for i in app.local_tree.get_children() if i.isdigit()]

    def folders_shown(self, app):
        return [app.local_tree.item(i)["text"] for i in app.local_tree.get_children() if i.startswith("dir:")]

    def rows(self, app):
        t = app.local_tree
        return [(i, t.item(i)["text"]) for i in t.get_children()]

    def test_list_shows_up_folders_then_files(self):
        os.makedirs(os.path.join(self.folder, "Caps", "Winter"))
        os.mkdir(os.path.join(self.folder, "shirts"))
        app = self.make(FakeMachines([MACHINE_A]), watch_ms=0)
        app.folder_var.set(self.folder)
        app.load_folder()
        self.assertEqual(self.rows(app), [("up", ".."), ("dir:Caps", "Caps"), ("dir:shirts", "shirts"),
                                          ("0", "CAP.dsb"), ("1", "LOGO.DST")])
        self.assertTrue(app.local_tree.item("up")["image"] and app.local_tree.item("dir:Caps")["image"])
        self.assertIn("2 folder(s), 2 design file(s)", app.status_var.get())
        app.local_tree.selection_set(["up", "dir:Caps"])  # selecting these isn't a file to send
        self.root.update()
        self.assertTrue(app.btn_sel_to.instate(["disabled"]))

    def test_enter_on_a_folder_and_on_dotdot(self):
        os.makedirs(os.path.join(self.folder, "Caps", "Winter"))
        with open(os.path.join(self.folder, "Caps", "CAP FRONT.DST"), "wb") as fh:
            fh.write(b"x")
        app = self.make(FakeMachines([MACHINE_A]), watch_ms=0)
        app.folder_var.set(self.folder)
        app.load_folder()
        caps = os.path.join(self.folder, "Caps")
        app.local_tree.focus("dir:Caps")
        app._open_folder_row(None)  # Enter
        self.assertEqual(app.folder_var.get(), caps)
        self.assertEqual(self.rows(app), [("up", ".."), ("dir:Winter", "Winter"), ("0", "CAP FRONT.DST")])
        from machine_files import settings as st
        self.assertEqual(st.load(self.settings_file)["lastFolder"], caps, "remembered")
        app.local_tree.focus("up")
        app._open_folder_row(None)  # Enter on ".."
        self.assertEqual(app.folder_var.get(), self.folder)
        self.assertIn("LOGO.DST", self.names_shown(app))

    def test_a_folder_whose_name_ends_in_a_space(self):
        # The real case: "Embroidery legacy " (trailing space) said "No such file or directory" because
        # the path was trimmed. (Windows doesn't allow such names, so this runs where they can exist.)
        legacy = os.path.join(self.folder, "Legacy ")
        try:
            os.mkdir(legacy)
        except OSError:
            self.skipTest("this file system doesn't allow a name ending in a space")
        if "Legacy " not in os.listdir(self.folder):  # Windows quietly makes "Legacy"
            self.skipTest("this file system doesn't keep a trailing space")
        with open(os.path.join(legacy, "OLD LOGO.DST"), "wb") as fh:
            fh.write(b"x")
        app = self.make(FakeMachines([MACHINE_A]), watch_ms=0)
        app.folder_var.set(self.folder)
        app.load_folder()
        self.assertIn(("dir:Legacy ", "Legacy "), self.rows(app))
        app.local_tree.focus("dir:Legacy ")
        app._open_folder_row(None)
        self.assertEqual(app.folder_var.get(), legacy)
        self.assertEqual(self.names_shown(app), ["OLD LOGO.DST"])
        self.assertNotIn("Can't read", app.status_var.get())
        app.refresh_folder()
        self.assertEqual(self.names_shown(app), ["OLD LOGO.DST"], "↻ keeps the space too")

    def test_a_pasted_path_with_stray_spaces_still_works(self):
        app = self.make(FakeMachines([MACHINE_A]), watch_ms=0)
        app.folder_var.set("  " + self.folder + "  ")
        app.load_folder()
        self.assertEqual(self.names_shown(app), ["CAP.dsb", "LOGO.DST"])

    def test_no_dotdot_at_the_top_of_a_drive(self):
        app = self.make(FakeMachines([MACHINE_A]), watch_ms=0)
        app.folder_var.set(os.path.abspath(os.sep))
        app.load_folder()
        self.assertNotIn("up", app.local_tree.get_children())

    @unittest.skipIf(HAVE_TK and tk.TkVersion < 8.6, "old Tk (8.5) can't show a window reliably")
    def test_real_double_clicks(self):
        """Double-clicks the way a person does: two clicks on a row of a VISIBLE window."""
        os.makedirs(os.path.join(self.folder, "Caps"))
        app = self.make(FakeMachines([MACHINE_A]), watch_ms=0)
        self.root.deiconify()
        self.root.geometry("800x420+40+40")
        app.folder_var.set(self.folder)
        app.load_folder()
        tree = app.local_tree

        def double_click(iid):
            for _ in range(40):
                self.root.update()
                if tree.bbox(iid):
                    break
                time.sleep(0.05)
            x, y, w, h = tree.bbox(iid)
            for _ in range(2):
                tree.event_generate("<ButtonPress-1>", x=x + 40, y=y + h // 2)
                tree.event_generate("<ButtonRelease-1>", x=x + 40, y=y + h // 2)
            self.root.update()

        double_click("dir:Caps")
        self.assertEqual(app.folder_var.get(), os.path.join(self.folder, "Caps"), "double-click opened Caps")
        double_click("up")
        self.assertEqual(app.folder_var.get(), self.folder, "double-click on .. went back up")

    def test_watcher_shows_a_new_folder(self):
        app = self.make(FakeMachines([MACHINE_A]), watch_ms=0)
        app.folder_var.set(self.folder)
        app.load_folder()
        os.mkdir(os.path.join(self.folder, "New jobs"))
        app._watch_folder()
        self.assertEqual(self.folders_shown(app), ["New jobs"])

    def test_folder_watcher_picks_up_new_and_removed_files(self):
        app = self.make(FakeMachines([MACHINE_A]), watch_ms=0)  # watcher driven by hand below
        app.sort_by(app.local_tree, "name")
        app.folder_var.set(self.folder)
        app.load_folder()
        self.assertEqual(self.names_shown(app), ["CAP.dsb", "LOGO.DST"])
        app.local_tree.selection_set("1")  # LOGO.DST
        with open(os.path.join(self.folder, "BADGE.DST"), "wb") as fh:
            fh.write(b"y" * 1500)
        open(os.path.join(self.folder, "ignored.txt"), "w").close()
        app._watch_folder()
        self.root.update()
        self.assertEqual(self.names_shown(app), ["BADGE.DST", "CAP.dsb", "LOGO.DST"])
        self.assertEqual(app.local_files, ["BADGE.DST", "CAP.dsb", "LOGO.DST"])
        self.assertEqual([app.local_files[int(i)] for i in app.local_tree.selection()], ["LOGO.DST"],
                         "the selection follows the file, not the row number")
        self.assertIn("new file", app.status_var.get())
        os.remove(os.path.join(self.folder, "CAP.dsb"))
        app._watch_folder()
        self.assertEqual(self.names_shown(app), ["BADGE.DST", "LOGO.DST"])
        self.assertIn("removed", app.status_var.get())
        app.status("unchanged")
        app._watch_folder()
        self.assertEqual(app.status_var.get(), "unchanged", "no news when nothing changed")

    def test_watcher_follows_the_folder_shown_not_a_half_typed_path(self):
        app = self.make(FakeMachines([MACHINE_A]), watch_ms=0)
        app.folder_var.set(self.folder)
        app.load_folder()
        app.folder_var.set(self.tmp.name)  # typing a different path, not confirmed yet
        with open(os.path.join(self.folder, "NEW.DST"), "wb") as fh:
            fh.write(b"z")
        app._watch_folder()
        self.assertIn("NEW.DST", app.local_files)

    def test_refresh_button_reads_the_folder_again(self):
        app = self.make(FakeMachines([MACHINE_A]), watch_ms=0)
        app.folder_var.set(self.folder)
        app.load_folder()
        with open(os.path.join(self.folder, "LATE.DSB"), "wb") as fh:
            fh.write(b"z")
        app.folder_refresh_btn.invoke()
        self.assertIn("LATE.DSB", self.names_shown(app))
        self.assertIn("Refreshed", app.status_var.get())
        grid = app.folder_refresh_btn.grid_info()
        self.assertEqual((int(grid["row"]), int(grid["column"])), (0, 2), "to the right of the folder button")

    def test_watcher_runs_on_its_own(self):
        app = self.make(FakeMachines([MACHINE_A]), watch_ms=50)
        app.folder_var.set(self.folder)
        app.load_folder()
        with open(os.path.join(self.folder, "AUTO.DST"), "wb") as fh:
            fh.write(b"z")
        end = time.time() + 3
        while time.time() < end and "AUTO.DST" not in app.local_files:
            self.root.update()
            time.sleep(0.02)
        self.assertIn("AUTO.DST", app.local_files)

    def test_title_and_header_show_the_version(self):
        with mock.patch.object(self.app_mod, "__version__", "2026.11.01.01"):
            app = self.make(FakeMachines([]), scan_on_start=False, watch_ms=0)
        self.assertEqual(self.root.title(), "OpenDecoDesk Machine Files 2026.11.01.01")
        self.assertEqual(app.version_label.cget("text"), "2026.11.01.01")
        head = app.version_label.master
        self.assertEqual(int(head.grid_info()["row"]), 0, "the header is the window's top row")
        texts = [w.cget("text") for w in head.winfo_children() if w.winfo_class() == "TLabel"]
        self.assertIn("OpenDecoDesk", texts)
        self.assertIn(" Machine Files", texts)
        self.assertIn(app._mark_img.width(), (24, 48), "the OpenDecoDesk mark is shown")
        # The version shows once: not again at the bottom beside "Save diagnostics…".
        others = [w for w in app.diag_btn.master.winfo_children() if w.winfo_class() == "TLabel"]
        self.assertFalse(any("2026.11.01.01" in str(w.cget("text")) for w in others))

    def test_a_dev_run_says_dev(self):
        from machine_files import __version__
        self.make(FakeMachines([]), scan_on_start=False, watch_ms=0)
        self.assertEqual(__version__, "dev")
        self.assertEqual(self.root.title(), "OpenDecoDesk Machine Files dev")

    def test_save_diagnostics_writes_version_state_and_log(self):
        from machine_files import __version__
        app = self.make(FakeMachines([MACHINE_A]), watch_ms=0)
        app.folder_var.set(self.folder)
        app.load_folder()
        out = os.path.join(self.tmp.name, "diag.txt")
        with mock.patch.object(self.app_mod.messagebox, "showinfo") as info:
            app.save_diagnostics(out)
            self.settle(app, timeout=60)  # the report runs a few system commands; CI machines can be slow
        with open(out, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn(f"OpenDecoDesk Machine Files {__version__}", text)
        self.assertIn("1201plus — 10.0.0.5", text)
        self.assertIn(f"Folder shown: {self.folder} — 2 design file(s)", text)
        self.assertIn("===== Log", text)
        self.assertIn("Diagnostics saved", app.status_var.get())
        self.assertTrue(info.called)

    def test_machines_found_by_the_sweep_say_so(self):
        fake = FakeMachines([])
        fake.find_machines = lambda progress=None: [{**MACHINE_A, "foundBy": "port 6000"}]
        app = self.make(fake, watch_ms=0)
        self.assertEqual(list(app.machine_combo["values"]), ["1201plus — 10.0.0.5"])
        self.assertIn("firewall", app.status_var.get())

    def test_verify_after_copy_to_machine(self):
        from tests.designs import SAMPLE, make_dst
        with open(os.path.join(self.folder, "REAL.DST"), "wb") as fh:
            fh.write(make_dst(SAMPLE, label="REAL"))
        fake = FakeMachines([MACHINE_A])
        fake.files[MACHINE_A["ip"]] = [{"name": "LOGO.001"}, {"name": "CAP.002"}]
        app = self.make(fake, watch_ms=0)
        self.assertTrue(app.verify_var.get(), "on by default")
        app.folder_var.set(self.folder)
        app.load_folder()
        app.local_tree.selection_set([str(app.local_files.index("REAL.DST"))])
        with mock.patch.object(self.app_mod.messagebox, "showwarning") as warn:
            app.copy_selected_to_machine()
            self.settle(app)
        self.assertFalse(warn.called)
        self.assertEqual(fake.stored_reads, 1, "the file was read back once")
        self.assertIn("Verified: each came back with the same stitches", app.status_var.get())

    def test_verify_reports_a_file_that_came_back_different(self):
        from tests.designs import SAMPLE, make_dsb, make_dst
        with open(os.path.join(self.folder, "REAL.DST"), "wb") as fh:
            fh.write(make_dst(SAMPLE))
        fake = FakeMachines([MACHINE_A])
        broken = list(SAMPLE)
        broken[5] = ("s", 99, 5)
        fake.convert = lambda data, name: make_dsb(broken, machine_style=True)
        app = self.make(fake, watch_ms=0)
        app.folder_var.set(self.folder)
        app.load_folder()
        app.local_tree.selection_set([str(app.local_files.index("REAL.DST"))])
        with mock.patch.object(self.app_mod.messagebox, "showwarning") as warn:
            app.copy_selected_to_machine()
            self.settle(app)
        self.assertTrue(warn.called)
        self.assertIn("REAL.DST: Different", warn.call_args[0][1])
        self.assertIn("first difference at stitch 6", warn.call_args[0][1])
        self.assertIn("didn't match", app.status_var.get())

    def test_verify_off_reads_nothing_back_and_is_remembered(self):
        fake = FakeMachines([MACHINE_A])
        app = self.make(fake, watch_ms=0)
        app.verify_chk.invoke()
        self.assertFalse(app.verify_var.get())
        app.folder_var.set(self.folder)
        app.load_folder()
        with mock.patch.object(self.app_mod.messagebox, "showwarning"):
            app.copy_all_to_machine()
            self.settle(app)
        self.assertEqual(fake.stored_reads, 0)
        self.assertNotIn("Verified", app.status_var.get())
        from machine_files import settings as st
        self.assertFalse(st.load(self.settings_file)["verifyAfterCopy"])

    def test_a_dsb_in_the_folder_doesnt_stop_saving_a_dst(self):
        from tests.designs import SAMPLE, make_dsb
        with open(os.path.join(self.folder, "CREST.DSB"), "wb") as fh:
            fh.write(make_dsb(SAMPLE))
        fake = FakeMachines([MACHINE_A])
        fake.files[MACHINE_A["ip"]] = [{"name": "CREST.007"}]
        fake.stored["CREST.007"] = make_dsb(SAMPLE, machine_style=True)
        app = self.make(fake, watch_ms=0)
        app.folder_var.set(self.folder)
        app.load_folder()
        app.copy_all_from_machine()  # Save as .DST off: CREST.DSB is already here
        self.settle(app)
        self.assertIn("Nothing to copy — 1 file(s) already in the folder", app.status_var.get())
        app.dst_chk.invoke()          # on: a .DST is a different file
        app.copy_all_from_machine()
        self.settle(app)
        self.assertIn("CREST.DST", os.listdir(self.folder))
        self.assertIn("CREST.DSB", os.listdir(self.folder))
        app.copy_all_from_machine()   # and now that the .DST is here too, nothing more to do
        self.settle(app)
        self.assertIn("Nothing to copy", app.status_var.get())

    def test_save_as_dst_from_the_machine(self):
        from machine_files import settings as st
        from machine_files import stitches
        from tests.designs import SAMPLE, make_dsb, make_dst
        fake = FakeMachines([MACHINE_A])
        fake.files[MACHINE_A["ip"]] = [{"name": "CREST.007"}, {"name": "JUNK.008"}]
        fake.stored["CREST.007"] = make_dsb(SAMPLE, machine_style=True)  # JUNK isn't a design
        app = self.make(fake, watch_ms=0)
        self.assertFalse(app.dst_var.get(), "off by default")
        app.dst_chk.invoke()
        self.assertTrue(st.load(self.settings_file)["saveAsDst"], "remembered")
        app.folder_var.set(self.folder)
        app.load_folder()
        with mock.patch.object(self.app_mod.messagebox, "showwarning") as warn:
            app.copy_all_from_machine()
            self.settle(app)
        saved = sorted(os.listdir(self.folder))
        self.assertIn("CREST.DST", saved)
        self.assertIn("JUNK.DSB", saved, "a file that can't be converted is kept as it came")
        with open(os.path.join(self.folder, "CREST.DST"), "rb") as fh:
            dst = fh.read()
        self.assertTrue(stitches.compare(make_dst(SAMPLE), "orig.dst", dst, "saved.dst")["match"])
        self.assertIn("JUNK.008", warn.call_args_list[0][0][1])
        self.assertIn("as .DST", app.status_var.get())

    def test_verify_after_copy_from_machine_reads_twice(self):
        fake = FakeMachines([MACHINE_A])
        fake.files[MACHINE_A["ip"]] = [{"name": "NEW DESIGN.003"}]
        app = self.make(fake, watch_ms=0)
        app.folder_var.set(self.folder)
        app.load_folder()
        reads = []
        real = fake.download_file
        fake.download_file = lambda ip, stored: reads.append(stored) or real(ip, stored)
        app.copy_all_from_machine()
        self.settle(app)
        self.assertEqual(reads, ["NEW DESIGN.003", "NEW DESIGN.003"])
        self.assertIn("Verified: each matches the machine's copy exactly", app.status_var.get())

    def test_copy_all_to_machine_skips_what_is_there(self):
        fake = FakeMachines([MACHINE_A])
        fake.files[MACHINE_A["ip"]] = [{"name": "LOGO.001"}]
        app = self.make(fake)
        app.folder_var.set(self.folder)
        app.load_folder()
        with mock.patch.object(self.app_mod.messagebox, "askyesno") as ask, \
                mock.patch.object(self.app_mod.messagebox, "showwarning"), \
                mock.patch.object(self.app_mod.messagebox, "showerror"):
            app.copy_all_to_machine()
            self.settle(app)
        self.assertFalse(ask.called, "copying doesn't ask first")
        self.assertIn("1 already there, skipped", app.status_var.get())
        self.assertEqual([s[1] for s in fake.sent], ["CAP.dsb"])
        self.assertEqual(len(app.machine_rows), 2)  # re-read after sending
        self.assertIn("Copied 1 file", app.status_var.get())

    def test_copy_all_from_machine_saves_dsb_and_skips_what_is_there(self):
        # The folder has LOGO.DST and CAP.dsb: CAP is already here as a .DSB and is skipped; LOGO isn't
        # (only as .DST), so LOGO.DSB is saved beside it.
        fake = FakeMachines([MACHINE_A])
        fake.files[MACHINE_A["ip"]] = [{"name": "LOGO.001"}, {"name": "CAP.002"}, {"name": "NEW DESIGN.003"},
                                        {"name": "马头机~1.008"}]
        app = self.make(fake)
        app.folder_var.set(self.folder)
        app.load_folder()
        app.copy_all_from_machine()
        self.settle(app)
        self.assertEqual(sorted(os.listdir(self.folder)),
                         ["CAP.dsb", "LOGO.DSB", "LOGO.DST", "NEW DESIGN.DSB", "readme.txt", "马头机~1.DSB"])
        with open(os.path.join(self.folder, "NEW DESIGN.DSB"), "rb") as fh:
            self.assertEqual(fh.read(), b"LA:NEW DESIGN.003")
        self.assertIn("Copied 3 file", app.status_var.get())
        self.assertIn("1 already there", app.status_var.get())
        self.assertIn("NEW DESIGN.DSB", app.local_files)  # the folder list was re-read

    def test_hostile_names_from_a_machine_stay_in_the_folder(self):
        fake = FakeMachines([MACHINE_A])
        fake.files[MACHINE_A["ip"]] = [{"name": "../../escaped.003"}, {"name": "/tmp/absolute.004"},
                                        {"name": "CON.005"}]
        app = self.make(fake)
        app.folder_var.set(self.folder)
        app.load_folder()
        app.copy_all_from_machine()
        self.settle(app)
        self.assertEqual(sorted(os.listdir(self.folder)),
                         ["CAP.dsb", "LOGO.DST", "_.._escaped.DSB", "_CON.DSB", "_tmp_absolute.DSB", "readme.txt"])
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "escaped.DSB")))
        self.assertIn("Copied 3 file", app.status_var.get())

    def test_copy_from_machine_reports_a_refusal(self):
        fake = FakeMachines([MACHINE_A])
        fake.files[MACHINE_A["ip"]] = [{"name": "BROKEN.004"}]
        app = self.make(fake)
        app.folder_var.set(self.folder)
        app.load_folder()
        with mock.patch.object(self.app_mod.messagebox, "showerror") as err:
            app.copy_all_from_machine()
            self.settle(app)
        self.assertIn("refused to send", err.call_args[0][1])
        self.assertEqual(sorted(os.listdir(self.folder)), ["CAP.dsb", "LOGO.DST", "readme.txt"])

    def shown(self, tree):
        return [(tree.item(i)["text"], [str(v) for v in tree.item(i)["values"]])
                for i in tree.get_children() if i.isdigit()]

    def test_folder_list_columns_and_sorting(self):
        with open(os.path.join(self.folder, "BIG.DST"), "wb") as fh:
            fh.write(b"x" * 5120)
        os.utime(os.path.join(self.folder, "BIG.DST"), (1_600_000_000, 1_600_000_000))
        app = self.make(FakeMachines([MACHINE_A]), watch_ms=0)
        app.folder_var.set(self.folder)
        app.load_folder()
        tree = app.local_tree
        self.assertEqual(app.local_files, ["CAP.dsb", "LOGO.DST", "BIG.DST"], "newest first by default")
        self.assertEqual(tree.heading("modified")["text"], "MODIFIED ▼")
        self.assertRegex(self.shown(tree)[0][1][0], r"^2023-11-1\d \d\d:\d\d$")
        self.assertEqual(self.shown(tree)[2][1][1], "5.0")
        tree.selection_set("2")  # BIG.DST
        app.sort_by(tree, "size")
        self.assertEqual(app.local_files[0], "BIG.DST", "biggest first")
        self.assertEqual(app._selected(tree, app.local_files), ["BIG.DST"], "the selection follows the file")
        app.sort_by(tree, "name")
        self.assertEqual(app.local_files, ["BIG.DST", "CAP.dsb", "LOGO.DST"])
        app.sort_by(tree, "name")
        self.assertEqual(app.local_files, ["LOGO.DST", "CAP.dsb", "BIG.DST"])
        self.assertEqual((tree.heading("#0")["text"], tree.heading("modified")["text"]), ("NAME ▼", "MODIFIED"))

    def test_machine_list_columns_and_sorting_are_remembered(self):
        fake = FakeMachines([MACHINE_A])
        fake.files[MACHINE_A["ip"]] = [{"name": "zeta.001", "size": 2048, "modified": "2026-03-01 10:00:00"},
                                       {"name": "Alpha.002", "size": 10240, "modified": "2026-01-01 09:30:00"},
                                       {"name": "mid.003", "size": None, "modified": None}]
        app = self.make(fake, watch_ms=0)
        names = lambda a: [r["name"] for r in a.machine_rows]
        self.assertEqual(names(app), ["Alpha", "mid", "zeta"], "by name by default")
        self.assertEqual([str(v) for v in app.machine_tree.item("0")["values"]],
                         ["2", "Alpha", "2026-01-01 09:30", "10.0"])
        app.machine_tree.selection_set("0")
        app.sort_by(app.machine_tree, "modified")
        self.assertEqual(names(app), ["zeta", "Alpha", "mid"], "newest first, no date last")
        self.assertEqual([r["name"] for r in app._selected(app.machine_tree, app.machine_rows)], ["Alpha"])
        app.sort_by(app.machine_tree, "slot")
        self.assertEqual(names(app), ["zeta", "Alpha", "mid"])
        app.sort_by(app.machine_tree, "size")
        app.sort_by(app.machine_tree, "size")
        self.assertEqual(names(app), ["zeta", "Alpha", "mid"], "smallest first, no size still last")
        app.sort_by(app.local_tree, "size")
        self.close_window()

        self.hide_window()
        app2 = self.make(fake, watch_ms=0)
        self.assertEqual(app2.settings["machineSort"], {"column": "size", "descending": False})
        self.assertEqual(app2.settings["localSort"], {"column": "size", "descending": True})
        self.assertEqual(app2.machine_tree.heading("size")["text"], "SIZE (KB) ▲")
        self.assertEqual(app2.local_tree.heading("size")["text"], "SIZE (KB) ▼")
        self.assertEqual(names(app2), ["zeta", "Alpha", "mid"])

    def test_one_selected_design_is_pictured_above_the_buttons(self):
        from tests.designs import SAMPLE, make_dst
        with open(os.path.join(self.folder, "REAL.DST"), "wb") as fh:
            fh.write(make_dst(SAMPLE))
        os.makedirs(os.path.join(self.folder, "Caps"))
        app = self.make(FakeMachines([MACHINE_A]), watch_ms=0)
        app.folder_var.set(self.folder)
        app.load_folder()
        tree = app.local_tree
        shown = lambda: app.preview_box.winfo_manager() == "grid"
        pick = lambda *iids: (tree.selection_set(list(iids)), self.root.update())
        real = str(app.local_files.index("REAL.DST"))
        self.assertFalse(shown())
        self.assertLess(int(app.preview_box.grid_info().get("row", 1)),
                        int(app.btn_all_from.grid_info()["row"]))
        pick(real)
        self.assertTrue(shown())
        self.assertLess(int(app.preview_box.grid_info()["row"]), int(app.btn_all_from.grid_info()["row"]))
        self.assertTrue(app.preview_canvas.find_all())
        self.assertIn("stitches", app.preview_var.get())
        pick(str(app.local_files.index("CAP.dsb")))  # not really a design
        self.assertTrue(shown())
        self.assertEqual(app.preview_var.get(), "No stitches found.")
        pick("0", "1")
        self.assertFalse(shown(), "two files: no picture")
        pick("dir:Caps")
        self.assertFalse(shown(), "a folder: no picture")
        pick(real)
        os.remove(os.path.join(self.folder, "REAL.DST"))
        app.refresh_folder()
        self.root.update()
        self.assertFalse(shown(), "the file went away")

    @unittest.skipIf(HAVE_TK and tk.TkVersion < 8.6, "old Tk (8.5) can't show a window reliably")
    def test_the_folder_list_keeps_its_width(self):
        from tests.designs import SAMPLE, make_dst
        with open(os.path.join(self.folder, "A VERY LONG DESIGN NAME " * 4 + ".DST"), "wb") as fh:
            fh.write(make_dst(SAMPLE))
        app = self.make(FakeMachines([MACHINE_A]), watch_ms=0)
        app.folder_var.set(self.folder)
        app.load_folder()
        frame = app.local_tree.master

        def width():
            for _ in range(5):
                self.root.update()
                time.sleep(0.02)
            return frame.winfo_width(), app.machine_tree.master.winfo_x()

        before = width()
        app.status("Copied 12 file(s) to the machine. " * 12)
        self.assertEqual(width(), before, "a long status message")
        app.local_tree.selection_set("0")
        self.assertEqual(width(), before, "the picture appearing")
        with mock.patch.object(self.app_mod.messagebox, "showwarning") as warn:  # the fakes can't be verified
            app.copy_all_to_machine()
            self.settle(app)
        self.assertTrue(warn.called)
        self.assertEqual(width(), before, "after a copy")

    def test_update_button_appears_and_installs(self):
        calls = []

        class Updater:
            def check(self, version):
                return {"version": "2026.12.05.01"} if version == "2026.11.01.01" else None

            def install(self, info, progress):
                calls.append("install")
                return "/new/app", True

            def launch(self, path):
                calls.append(("launch", path))

        app = self.make(FakeMachines([MACHINE_A]), watch_ms=0, updater=Updater(), version="2026.11.01.01")
        app._checker.join(5)
        self.settle(app)
        time.sleep(0.1)
        self.root.update()
        self.assertEqual(app.update_btn.winfo_manager(), "grid")
        self.assertEqual(app.update_btn.cget("text"), "Click Here to Update to 2026.12.05.01")
        self.assertEqual((str(app.update_btn.cget("background")), str(app.update_btn.cget("foreground"))),
                         (look.ORANGE, "white"), "stands out from the window")
        with mock.patch.object(app, "quit", side_effect=lambda: calls.append("quit")):
            app.update_btn.invoke()
            self.settle(app)
        self.assertEqual(calls, ["install", ("launch", "/new/app"), "quit"])

    def test_no_update_button_without_a_newer_release_or_internet(self):
        class Offline:
            def check(self, version):
                raise OSError("no internet")

        for kw in ({}, {"updater": Offline()}):
            app = self.make(FakeMachines([MACHINE_A]), watch_ms=0, **kw)
            app._checker.join(5)
            self.root.update()
            self.assertEqual(app.update_btn.winfo_manager(), "")
            self.close_window()
            self.hide_window()

    def test_a_failed_update_leaves_the_app_open(self):
        class Updater:
            def check(self, version):
                return None

            def install(self, info, progress):
                raise RuntimeError("The download didn't match")

        app = self.make(FakeMachines([MACHINE_A]), watch_ms=0, updater=Updater())
        app._offer_update({"version": "2026.12.05.01"})
        with mock.patch.object(self.app_mod.messagebox, "showerror") as err, mock.patch.object(app, "quit") as quit_:
            app.update_btn.invoke()
            self.settle(app)
        self.assertIn("didn't match", err.call_args[0][1])
        self.assertIn("antivirus", err.call_args[0][1], "says what may be blocking it")
        self.assertIn("/releases/latest", err.call_args[0][1])
        self.assertFalse(quit_.called)
        self.assertTrue(self.enabled(app.update_btn), "can be tried again")

    def test_the_startup_check_can_be_turned_off(self):
        asked = []

        class Updater:
            def check(self, version):
                asked.append(version)
                return {"version": "2026.12.05.01"}

        app = self.make(FakeMachines([MACHINE_A]), watch_ms=0, updater=Updater(), version="2026.11.01.01")
        app._checker.join(5)
        self.assertEqual(len(asked), 1, "on by default")
        self.assertTrue(app.check_updates_var.get())
        app.check_updates_chk.invoke()
        self.assertFalse(st.load(self.settings_file)["checkUpdates"], "remembered")
        self.close_window()
        self.hide_window()

        asked.clear()
        app = self.make(FakeMachines([MACHINE_A]), watch_ms=0, updater=Updater(), version="2026.11.01.01")
        self.root.update()
        self.assertEqual(asked, [], "not asked at startup")
        self.assertFalse(app.check_updates_var.get())
        self.assertEqual(app.update_btn.winfo_manager(), "")
        app.check_updates_chk.invoke()  # turned back on: asks now
        app._checker.join(5)
        self.settle(app)
        time.sleep(0.1)
        self.root.update()
        self.assertEqual(len(asked), 1)
        self.assertEqual(app.update_btn.winfo_manager(), "grid")
        self.assertTrue(st.load(self.settings_file)["checkUpdates"])

    def test_the_update_button_clicks_like_a_button_and_greys_when_disabled(self):
        pressed = []
        button = look.AccentButton(self.root, command=lambda: pressed.append(1), text="Go")
        self.addCleanup(button.destroy)
        button.grid(row=9, column=0)
        self.root.update()
        click = lambda x: button._activated(mock.Mock(type=tk.EventType.ButtonRelease, x=x, y=3))
        click(3)
        click(-20)  # dragged off before letting go
        button._activated(mock.Mock(type=tk.EventType.KeyPress))
        self.assertEqual(len(pressed), 2)
        button.state(["disabled"])
        button.invoke()
        click(3)
        self.assertEqual(len(pressed), 2)
        self.assertTrue(button.instate(["disabled"]))
        self.assertEqual(str(button.cget("background")), look.BRAND_MUTED)
        button.state(["!disabled"])
        self.assertEqual(str(button.cget("background")), look.ORANGE)

    def test_remembers_folder_and_machine_by_mac(self):
        fake = FakeMachines([MACHINE_A, MACHINE_B])
        app = self.make(fake)
        app.folder_var.set(self.folder)
        app.load_folder()
        app.machine_combo.current(1)
        app._machine_picked()
        self.settle(app)
        self.close_window()

        # Next run: machine B has a new address; it's still the one picked.
        self.hide_window()
        moved_b = {**MACHINE_B, "ip": "10.0.0.77"}
        app2 = self.make(FakeMachines([MACHINE_A, moved_b]))
        self.assertEqual(app2.folder_var.get(), self.folder)
        self.assertEqual(app2.machine["ip"], "10.0.0.77")

        # A run where no machine answers still offers the last one at its last address.
        self.close_window()
        self.hide_window()
        app3 = self.make(FakeMachines([]))
        self.assertEqual(list(app3.machine_combo["values"]), ["1501ultra — 10.0.0.77 (last seen)"])
        self.assertEqual(app3.machine["mac"], MACHINE_B["mac"])


if __name__ == "__main__":
    unittest.main()
