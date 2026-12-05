"""Updating from a release, with GitHub stood in for."""

import hashlib
import io
import json
import os
import ssl
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from machine_files import update

NEW = "2026.12.05.01"


def release(data, name, tag="v" + NEW, **changes):
    asset = {"name": name, "size": len(data), "digest": "sha256:" + hashlib.sha256(data).hexdigest(),
             "browser_download_url": f"{update.DOWNLOAD_PREFIX}{tag}/{name}"}
    asset.update(changes)
    return {"tag_name": tag, "assets": [{"name": "something-else.txt"}, asset]}


def github(rel, data=b""):
    def opener(url, timeout):
        return io.BytesIO(json.dumps(rel).encode() if url == update.LATEST_URL else data)
    return opener


def info_for(data, name):
    return update.check("2026.01.01.01", opener=github(release(data, name)),
                        system="win32" if name.endswith(".exe") else "darwin", machine="arm64")


def read(path):
    with open(path, "rb") as fh:
        return fh.read()


def write(path, data):
    with open(path, "wb") as fh:
        fh.write(data)


class CheckTests(unittest.TestCase):
    def check(self, rel, current="2026.11.01.01", system="win32", machine="AMD64"):
        return update.check(current, opener=github(rel), system=system, machine=machine)

    def test_a_newer_release_is_found(self):
        found = self.check(release(b"abc", update.WINDOWS_ASSET))
        self.assertEqual((found["version"], found["name"], found["size"]), (NEW, update.WINDOWS_ASSET, 3))
        mac = self.check(release(b"abc", update.MAC_ASSET), system="darwin", machine="arm64")
        self.assertEqual(mac["name"], update.MAC_ASSET)

    def test_versions_compare_as_numbers(self):
        rel = release(b"abc", update.WINDOWS_ASSET, tag="v2026.11.01.100")
        self.assertTrue(self.check(rel, current="2026.11.01.99"))
        self.assertIsNone(self.check(rel, current="2026.11.01.100"), "the same")
        self.assertIsNone(self.check(rel, current="2026.11.02.01"), "older")

    def test_nothing_is_asked_when_there_could_be_no_update(self):
        asked = mock.Mock()
        for current, system, machine in (("dev", "win32", "AMD64"), ("2026.01.01.01", "linux", "x86_64"),
                                         ("2026.01.01.01", "darwin", "x86_64")):
            self.assertIsNone(update.check(current, opener=asked, system=system, machine=machine))
        asked.assert_not_called()

    def test_a_download_that_cant_be_trusted_isnt_offered(self):
        for changes in ({"digest": None}, {"digest": "md5:abc"}, {"size": 0},
                        {"browser_download_url": "https://example.com/x.exe"}):
            self.assertIsNone(self.check(release(b"abc", update.WINDOWS_ASSET, **changes)), changes)
        self.assertIsNone(self.check(release(b"abc", update.MAC_ASSET)), "no Windows download in it")
        self.assertIsNone(self.check({"tag_name": "nightly", "assets": []}))


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = os.path.join(self.tmp.name, "apps")
        os.mkdir(self.dir)
        self.downloads = os.path.join(self.tmp.name, "Downloads")
        self.exe = os.path.join(self.dir, "Machine Files.exe")
        write(self.exe, b"old")

    def install(self, data, served=None, **kw):
        info = info_for(data, update.WINDOWS_ASSET)
        return update.install(info, exe=self.exe, system="win32", downloads=self.downloads,
                              opener=github(None, data if served is None else served), **kw)

    def test_replaces_the_running_copy_and_clears_the_old_one_next_time(self):
        said = []
        path, replaced = self.install(b"new program", progress=said.append)
        self.assertEqual((path, replaced), (self.exe, True))
        self.assertEqual(read(self.exe), b"new program")
        self.assertEqual(read(self.exe + update.OLD_SUFFIX), b"old")
        self.assertIn("100%", said[-1])
        update.remove_replaced_copy(exe=self.exe, system="win32", frozen=True)
        self.assertEqual(os.listdir(self.dir), ["Machine Files.exe"])

    def test_a_wrong_or_short_download_changes_nothing(self):
        for served in (b"new progrAm", b"new", b"new program and more"):
            with self.assertRaisesRegex(RuntimeError, "didn't match"):
                self.install(b"new program", served=served)
            self.assertEqual(os.listdir(self.dir), ["Machine Files.exe"])
            self.assertEqual(read(self.exe), b"old")

    def test_a_lost_connection_changes_nothing(self):
        def broken(url, timeout):
            raise OSError("network is down")
        with self.assertRaisesRegex(RuntimeError, "network is down"):
            update.install(info_for(b"new", update.WINDOWS_ASSET), exe=self.exe, system="win32", opener=broken)
        self.assertEqual(os.listdir(self.dir), ["Machine Files.exe"])

    def test_a_copy_that_cant_be_replaced_leaves_the_new_one_in_downloads(self):
        with mock.patch.object(update, "_can_replace", return_value=False):
            path, replaced = self.install(b"new program")
        self.assertFalse(replaced)
        self.assertEqual(os.path.dirname(path), self.downloads)
        self.assertIn(NEW, os.path.basename(path))
        self.assertEqual((read(path), read(self.exe)), (b"new program", b"old"))

    def test_a_translocated_mac_app_isnt_replaced(self):
        self.assertFalse(update._can_replace("/private/var/folders/x/AppTranslocation/y/d/" + update.MAC_APP))

    def test_a_folder_that_cant_be_written_isnt_replaced(self):
        # As Program Files on Windows: os.access says yes, making anything there is refused.
        with mock.patch.object(update.os, "mkdir", side_effect=PermissionError("denied")):
            self.assertFalse(update._can_replace(self.exe))
        self.assertTrue(update._can_replace(self.exe))
        self.assertEqual(os.listdir(self.dir), ["Machine Files.exe"], "nothing left from the try")

    @unittest.skipUnless(sys.platform == "darwin", "unpacks with macOS's ditto")
    def test_mac_app_is_unpacked_and_swapped_in(self):
        def bundle(at, text):
            os.makedirs(os.path.join(at, "Contents", "MacOS"))
            program = os.path.join(at, "Contents", "MacOS", "run")
            write(program, text)
            os.chmod(program, 0o755)
            os.symlink("run", os.path.join(at, "Contents", "MacOS", "link"))
            return program

        old = bundle(os.path.join(self.dir, "Renamed By Someone.app"), b"old")
        built = os.path.join(self.tmp.name, "built", update.MAC_APP)
        bundle(built, b"new")
        archive = os.path.join(self.tmp.name, "a.zip")
        subprocess.run(["/usr/bin/ditto", "-c", "-k", "--keepParent", built, archive], check=True)
        data = read(archive)
        path, replaced = update.install(info_for(data, update.MAC_ASSET), exe=old, system="darwin",
                                        opener=github(None, data))
        self.assertEqual((path, replaced), (os.path.join(self.dir, "Renamed By Someone.app"), True))
        self.assertEqual(read(old), b"new")
        self.assertTrue(os.access(old, os.X_OK))
        self.assertTrue(os.path.islink(os.path.join(path, "Contents", "MacOS", "link")))
        update.remove_replaced_copy(exe=old, system="darwin", frozen=True)
        self.assertEqual(sorted(os.listdir(self.dir)), ["Machine Files.exe", "Renamed By Someone.app"],
                         "no old copy or half-made folder left")


class CertificateTests(unittest.TestCase):
    def test_windows_also_uses_the_list_the_build_carries(self):
        theirs = mock.Mock()
        theirs.where.return_value = "list.pem"
        with mock.patch.dict(sys.modules, {"certifi": theirs}), mock.patch.object(update.ssl, "create_default_context") as made:
            self.assertIs(update._context("win32"), made.return_value)
        made.return_value.load_verify_locations.assert_called_once_with("list.pem")

    def test_certificates_are_still_checked_without_certifi(self):
        for system, modules in (("win32", {"certifi": None}), ("linux", {})):
            with mock.patch.dict(sys.modules, modules):
                context = update._context(system)
            self.assertEqual((context.verify_mode, context.check_hostname), (ssl.CERT_REQUIRED, True))


class LaunchTests(unittest.TestCase):
    def test_starts_the_new_copy_afresh(self):
        with mock.patch.object(update.subprocess, "Popen") as popen:
            update.launch("/x/new.exe", system="win32")
        self.assertEqual(popen.call_args[0][0], ["/x/new.exe"])
        self.assertEqual(popen.call_args[1]["env"]["PYINSTALLER_RESET_ENVIRONMENT"], "1")
        with mock.patch.object(update.subprocess, "run") as run:
            update.launch("/x/New.app", system="darwin")
        self.assertEqual(run.call_args[0][0], ["/usr/bin/open", "-n", "/x/New.app"])

    def test_says_where_it_is_if_it_wont_start(self):
        with mock.patch.object(update.subprocess, "Popen", side_effect=OSError("blocked")):
            with self.assertRaisesRegex(RuntimeError, "/x/new.exe"):
                update.launch("/x/new.exe", system="win32")


if __name__ == "__main__":
    unittest.main()
