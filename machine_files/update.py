"""Updating the built app from its GitHub releases: is there a newer one, download it, put it
where this copy is, start it. No Tk.

Only a release build does any of this (it has a date version; a run from source says "dev"). The one thing
asked of the network when the app opens is GitHub's "latest release" for this project. Nothing is
downloaded until the update button is clicked, and a download is only used if its size and SHA-256 match
what GitHub lists for it.

The same file is in every OpenDecoDesk desktop app (Machine Files, Thread Charts, Stitch Analyzer); only
APP_NAME and REPO differ. Change them together.
"""

import hashlib
import json
import logging
import os
import platform
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import urllib.request

APP_NAME = "OpenDecoDesk Machine Files"
REPO = "OpenDecoDesk/opendecodesk-machine-files"

log = logging.getLogger(__name__)
LATEST_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
DOWNLOAD_PREFIX = f"https://github.com/{REPO}/releases/download/"
# The release's downloads, as CI names them.
WINDOWS_ASSET = APP_NAME.replace(" ", "-") + "-Windows.exe"
MAC_ASSET = APP_NAME.replace(" ", "-") + "-macOS-AppleSilicon.zip"
MAC_APP = APP_NAME + ".app"
OLD_SUFFIX = ".before-update"  # the replaced copy, removed the next time the app starts
CHECK_TIMEOUT_SECONDS = 8
DOWNLOAD_TIMEOUT_SECONDS = 30  # without any data arriving
MAX_DOWNLOAD_BYTES = 200 * 1024 * 1024
_DATE_VERSION = re.compile(r"(\d{4})\.(\d{2})\.(\d{2})\.(\d{2,})")
RELEASES_PAGE = f"https://github.com/{REPO}/releases/latest"
# Said after any failed update: antivirus is the usual reason a download can't be put in place or started.
BLOCKED_HINT = ("If the update keeps failing, antivirus software may be blocking it. Pause it for a moment, try "
                "the update again, then turn it back on. Or download the new version from " + RELEASES_PAGE)


def failure_message(error):
    """What a person is told when an update fails: why, then what may help."""
    return f"{error}\n\n{BLOCKED_HINT}"


def version_key(version):
    """"2026.11.01.02" (or "v…") -> (2026, 11, 1, 2); None for anything else, "dev" included."""
    m = _DATE_VERSION.fullmatch(str(version or "").lstrip("v"))
    return tuple(int(g) for g in m.groups()) if m else None


def asset_name(system=None, machine=None):
    """The release download this computer can use, or None."""
    system = system or sys.platform
    if system == "win32":
        return WINDOWS_ASSET
    if system == "darwin" and (machine or platform.machine()) == "arm64":
        return MAC_ASSET
    return None


def _context(system=None):
    """What checks GitHub's certificate."""
    system = system or sys.platform
    context = ssl.create_default_context()
    # Python on Windows knows only the root certificates already in Windows' own store, and Windows adds
    # many of them the first time something else needs one: on a fresh Windows, GitHub's can't be checked.
    # So Windows builds also carry certifi's list (Mozilla's). A run from source may not have it.
    if system == "win32":
        try:
            import certifi
        except ImportError:
            log.info("update: certifi isn't installed; only Windows' own root certificates are used")
        else:
            context.load_verify_locations(certifi.where())
    # A built Mac app's Python looks for certificates where only the build machine had them.
    if system == "darwin" and os.path.exists("/etc/ssl/cert.pem"):
        context.load_verify_locations("/etc/ssl/cert.pem")
    return context


def _open(url, timeout):
    context = _context()
    request = urllib.request.Request(url, headers={"User-Agent": "opendecodesk-updater"})
    return urllib.request.urlopen(request, timeout=timeout, context=context)


def check(current, opener=_open, system=None, machine=None):
    """{version, name, url, size, sha256} of the latest release if it's newer than `current` and has a
    download for this computer; None if not (or `current` isn't a release). Raises OSError / ValueError
    if GitHub can't be asked."""
    mine, name = version_key(current), asset_name(system, machine)
    if mine is None or name is None:
        return None
    with opener(LATEST_URL, CHECK_TIMEOUT_SECONDS) as reply:
        release = json.loads(reply.read(1024 * 1024).decode("utf-8"))
    if not isinstance(release, dict):
        raise ValueError("GitHub's answer isn't a release.")
    tag = str(release.get("tag_name") or "")
    theirs = version_key(tag)
    if theirs is None or theirs <= mine:
        log.info("update check: latest is %s, this is %s — nothing newer", tag or "(none)", current)
        return None
    for asset in release.get("assets") or []:
        if not isinstance(asset, dict) or asset.get("name") != name:
            continue
        url, size, digest = str(asset.get("browser_download_url") or ""), asset.get("size"), str(asset.get("digest") or "")
        sha = re.fullmatch(r"sha256:([0-9a-fA-F]{64})", digest)
        if url.startswith(DOWNLOAD_PREFIX) and isinstance(size, int) and 0 < size <= MAX_DOWNLOAD_BYTES and sha:
            log.info("update check: %s is available (this is %s)", tag, current)
            return {"version": tag.lstrip("v"), "name": name, "url": url, "size": size, "sha256": sha.group(1).lower()}
    log.warning("update check: %s is newer but has no usable %s", tag, name)
    return None


def download(info, path, progress=None, opener=_open):
    """Saves the release's download to `path`. Raises RuntimeError (and leaves nothing) unless all of
    it arrived and it's the file GitHub listed."""
    digest, got, shown = hashlib.sha256(), 0, -1
    try:
        with opener(info["url"], DOWNLOAD_TIMEOUT_SECONDS) as reply, open(path, "wb") as out:
            while got <= info["size"]:
                chunk = reply.read(64 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                digest.update(chunk)
                got += len(chunk)
                percent = min(100, got * 100 // info["size"])
                if progress and percent != shown:
                    shown = percent
                    progress(f"Downloading version {info['version']}… {percent}%")
        if got != info["size"] or digest.hexdigest() != info["sha256"]:
            raise RuntimeError("The download didn't match the release (cut short or changed) — try again.")
    except BaseException as e:
        _remove(path)
        if isinstance(e, OSError):
            raise RuntimeError(f"Couldn't download the update: {e}")
        raise


def running_copy(exe=None, system=None):
    """What an update replaces: the .app bundle on a Mac, the .exe on Windows."""
    exe, system = exe or sys.executable, system or sys.platform
    if system != "darwin":
        return exe
    path = exe
    while os.path.dirname(path) != path:
        if path.lower().endswith(".app"):
            return path
        path = os.path.dirname(path)
    raise RuntimeError("This copy isn't a Mac app, so it can't update itself.")


def _can_replace(target):
    # A Mac runs a freshly downloaded app that hasn't been moved from a read-only stand-in ("translocation").
    if "/AppTranslocation/" in target:
        return False
    # Tried, not asked: on Windows os.access says yes to any folder, Program Files included, and tempfile
    # then goes on trying names there for as good as ever.
    probe = os.path.join(os.path.dirname(target) or ".", ".opendecodesk-update-probe-" + os.urandom(6).hex())
    try:
        os.mkdir(probe)
    except OSError:
        return False
    _remove(probe)
    return True


def _unzip_mac(archive, into):
    # ditto, not zipfile: an app bundle has links and executable bits that have to survive.
    p = subprocess.run(["/usr/bin/ditto", "-x", "-k", archive, into], capture_output=True)
    if p.returncode:
        raise RuntimeError(f"Couldn't unpack the update: {p.stderr.decode('utf-8', 'replace').strip()}")


def install(info, progress=None, exe=None, system=None, opener=_open, downloads=None, unzip=_unzip_mac):
    """Downloads the release, unpacks it and puts it in place of this copy -> (path of the new app,
    True if it replaced this one). Where this copy can't be replaced (a folder that can't be written),
    the new one goes in the Downloads folder instead and this one is left alone."""
    system = system or sys.platform
    current = running_copy(exe, system)
    replace = _can_replace(current)
    if replace:
        home = os.path.dirname(current)
    else:
        home = downloads or os.path.join(os.path.expanduser("~"), "Downloads")
    try:
        os.makedirs(home, exist_ok=True)
        work = tempfile.mkdtemp(prefix=".opendecodesk-update-", dir=home)
    except OSError as e:
        raise RuntimeError(f"Couldn't save the update in {home}: {e}")
    try:
        fetched = os.path.join(work, info["name"])
        download(info, fetched, progress, opener)
        if system == "darwin":
            if progress:
                progress("Unpacking the update…")
            unpacked = os.path.join(work, "unpacked")
            unzip(fetched, unpacked)
            new = os.path.join(unpacked, MAC_APP)
            if not os.path.isdir(new):
                raise RuntimeError("The update doesn't hold the app — download it from the releases page.")
            elsewhere = os.path.join(home, f"{MAC_APP[:-4]} {info['version']}.app")
        else:
            new = fetched
            stem, ext = os.path.splitext(info["name"])
            elsewhere = os.path.join(home, f"{stem}-{info['version']}{ext}")
        if not replace:
            _remove(elsewhere)  # an earlier try at this same version
            os.rename(new, elsewhere)
            log.info("update: %s saved as %s", info["version"], elsewhere)
            return elsewhere, False
        # A running program can be renamed, though not overwritten.
        old = current + OLD_SUFFIX
        _remove(old)
        os.rename(current, old)
        try:
            os.rename(new, current)
        except OSError:
            os.rename(old, current)
            raise
        log.info("update: %s installed at %s", info["version"], current)
        return current, True
    except OSError as e:
        raise RuntimeError(f"Couldn't install the update: {e}")
    finally:
        _remove(work)


def launch(path, system=None):
    """Starts the new copy as a program of its own. Raises RuntimeError if it can't."""
    system = system or sys.platform
    # Tells a PyInstaller build it is a fresh start, not a helper of the copy that is closing.
    env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
    try:
        if system == "darwin":
            subprocess.run(["/usr/bin/open", "-n", path], check=True, env=env, capture_output=True)
        else:
            flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            subprocess.Popen([path], env=env, cwd=os.path.dirname(path), close_fds=True, creationflags=flags)
    except (OSError, subprocess.SubprocessError) as e:
        raise RuntimeError(f"The update is at {path} but couldn't be started: {e}")


def remove_replaced_copy(exe=None, system=None, frozen=None):
    """At start-up: clear away the copy the last update replaced (Windows can't while it still runs)."""
    if not (getattr(sys, "frozen", False) if frozen is None else frozen):
        return
    try:
        _remove(running_copy(exe, system) + OLD_SUFFIX)
    except RuntimeError:
        pass


def _remove(path):
    """Deletes a file or folder if it's there; what can't be deleted now is left."""
    try:
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path, ignore_errors=True)
        else:
            os.remove(path)
    except OSError:
        pass
