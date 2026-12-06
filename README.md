# OpenDecoDesk Machine Files

A small desktop app for copying embroidery designs between a folder on your computer and a
**SmartStitch** embroidery machine on your network — no vendor software, no website, nothing to
install besides the app itself.

![The Machine Files window: a folder of designs on the left, a machine's files on the right, the copy buttons between](docs/screenshot.png)

- **Left:** a folder (type a path and press Enter, or click the folder button). Only `.dst` and `.dsb` files are
  listed, with their name, modified date and size in KB — newest first until you pick another order. This list
  keeps its width; widening the window widens the machine's. The list updates by itself when files are added, changed or removed (checked every 2 seconds);
  ↻ beside the folder button reads it again straight away. The list starts with `..` (up a level) and the
  subfolders, then the design files: double-click `..` or a folder (or press Enter) to go there;
  Backspace also goes up.
- **Right:** the machines found on the network (↻ scans again) and the files on the one picked —
  slot number, name, modified date and size in KB as the machine lists them (its size is for its own stored
  form of the design, so it differs from the file on your computer). In name order until you pick another.
- **Sorting:** click any column heading in either list; click it again to reverse. Both lists' orders are
  remembered.
- **Preview:** select one design in the folder and it's drawn above the copy buttons, with its size, stitch
  count and number of colours. The files carry no thread colours, so the colours drawn only show where one
  block ends and the next begins.
- **The four buttons:** copy everything, or just the selected files, in either direction, straight away
  (there's no "are you sure?"). A file
  that's already on the other side is skipped, never overwritten: on the machine, by name (ignoring
  the extension and the machine's slot number); in the folder, by name *in the format being saved* —
  with Save as .DST on, a `LOGO.DSB` already there doesn't stop `LOGO.DST` being made.
- **Verify after copy** (under the buttons, on by default): each file is read back afterwards and
  checked. Sent to a machine, it's compared stitch by stitch — the machine stores every design in its
  own format (its `.DSB` form, header rewritten), so the file itself always changes but the stitches,
  colour changes and size must not. Copied off a machine, it's read a second time and must match the
  saved file byte for byte.
- **Save as .DST (from machine)** (off by default): files copied off a machine are saved as Tajima
  `.DST` instead of the machine's `.DSB` — the same stitches, with every needle change or stop as a
  colour change (how a `.DST` tells a machine to pause). Long moves are split into jumps; trims, which a
  `.DST` can't hold, are dropped. With Verify on, each `.DST` is checked against the machine's copy.
- It remembers the last folder, the machine, the two tick boxes and the lists' sorting. The machine is remembered by its
  network card's MAC address, so it's still picked when its IP address changes.

### Updates
When a released build opens, it asks GitHub whether this project has a newer release (that request is all it
sends; nothing about you or your files). If there is one, a bright orange **`Click Here to Update to <version>`**
button appears at the top right. Clicking it downloads the release, checks it against the size and SHA-256 GitHub
lists, puts it in place of the copy you're running, closes this one and starts the new one. If the app's
folder can't be written to, the new version is saved in Downloads instead and the app tells you where. A run
from source (`dev`) doesn't check. The first release with this has to be downloaded by hand; later ones update
from the button. On macOS, you may be asked again to let the new version find devices on your local network.

**Check for updates at startup**, the tick box beside it, turns that question off (it is on unless you
untick it; ticking it again asks straight away). If an update fails, the message also says that antivirus
software may be blocking it: pause it for a moment, try again, then turn it back on, or download the new
version from the Releases page.

### What works today
| | |
|---|---|
| Finding machines (UDP scan) | ✅ |
| Listing a machine's files | ✅ |
| Copying files **to** a machine | ✅ |
| Copying files **from** a machine | ✅ saved as `.DSB` — the machine keeps every design in its own form (a DST-style header with Barudan stitch records), whatever was sent — or converted to `.DST` with Save as .DST |
| Checking a copy (Verify after copy) | ✅ read back and compared stitch by stitch (to a machine) or byte for byte (from one) |
| Deleting files on a machine | ❌ disabled in the machines' firmware ([PROTOCOL.md §6](PROTOCOL.md)); clear files at the touchscreen |

### Compatibility
Tested on two SmartStitch machines, both with **Raynen** controllers:
- SmartStitch **1501 Ultra** (SD5314)
- SmartStitch **1201 Plus** (JD5315)

The app talks to the Raynen controller, not to anything SmartStitch-specific, so it should also work with
other machines that have a Raynen controller speaking the same network protocol
([PROTOCOL.md](PROTOCOL.md)). That's untested so far: if you try one, a note in the issues saying whether
it worked (with the file from **Save diagnostics…** if it didn't) helps.

### If no machines are found
When the network scan gets no reply, the app tries TCP port 6000 (the machines' file port) on every
address of the computer's networks and keeps the ones that answer like a machine. That gets through a
firewall that drops the scan's replies; it takes a few seconds. If that finds nothing either:
Click **Save diagnostics…** (bottom right) and send the file it saves. It holds the app's version, this
computer's network addresses, where the scan was sent and what came back, and on Windows the network
type (Public / Private), the firewall's state and any firewall rule for this app — the report isn't
sent anywhere by the app. The usual causes: the computer isn't on the machines' network (e.g. a remote
PC reached over Remote Desktop), or a firewall blocks the machines' replies. The vendor's app can stay
open: this one uses its own port for the replies.

## Download
From the [Releases](../../releases) page:
- **Windows:** `OpenDecoDesk-Machine-Files-Windows.exe` — one portable file, no install. Windows Firewall
  will ask to allow it on private networks the first time it scans; allow it.
- **macOS (Apple Silicon):** unzip `OpenDecoDesk-Machine-Files-macOS-AppleSilicon.zip`. The app isn't
  signed yet, so the first time, right-click it → Open. macOS then asks to let it find devices on your
  local network; allow it. On an Intel Mac, run it from source (below).

## Run from source
Python 3.9 or newer with Tk (standard library only — nothing to `pip install`):
```bash
python3 -m machine_files
```
On macOS, use the python.org installer or Homebrew's Python with Tk added (`brew install python-tk`; its
Tk 9 works).
Not Apple's `/usr/bin/python3`: its Tk 8.5 is deprecated and draws the window wrongly on current macOS.
If Python's Tk window never appears and the command just waits (often after a run was force-quit), macOS
is showing a hidden "reopen windows?" question; turn that off for Python with
`defaults write org.python.python ApplePersistenceIgnoreState -bool YES`.

## Tests
```bash
python3 -m unittest discover -s tests -t . -v
```
The protocol tests run against stub machines on loopback that speak the real frame shapes
(`tests/stubs.py`); the window tests drive the real window with a fake machine and are skipped
where Tk or a display isn't available.

## Making a release
Merge the changes to main, then run **Actions → CI → Run workflow** on main with **Publish a release**
ticked. CI runs the tests, builds both apps and publishes them as a release. The version is the date
(UTC) and the day's build number: the first release on 1 November 2026 is `2026.11.01.01`, a second one
that day `2026.11.01.02`. Nobody sets it by hand: the source says `dev`, and CI works the version out
from the existing tags and stamps it into the build (`scripts/release_version.py`). The release is
tagged `v<version>`; the download file names stay the same. The version shows in the window's title
bar and at the top of the window; a run from source or a build that isn't a release says `dev`.

## Build the apps yourself
```bash
python3 -m pip install --require-hashes -r build-requirements.txt
pyinstaller --noconfirm opendecodesk-machine-files.spec
```
A build made this way says `dev` for its version; only a release from CI carries a date version.

The app's icon (`icons/`: the OpenDecoDesk navy tile, cream hoop and orange D, here on a folder) is made
from its two drawings, `icons/icon-large.svg` (64 px and up) and `icons/icon-small.svg` (48 px and
under), with OpenDecoDesk's icon script: in a checkout of
[OpenDecoDesk](https://github.com/OpenDecoDesk/opendecodesk), `cd desktop && npm install`, then
`npx electron icons/make-icons.js --large=<this repo>/icons/icon-large.svg --small=<this repo>/icons/icon-small.svg --out=<this repo>/icons`.
Commit the `icon.icns`, `icon.ico` and `icon.png` it writes. The OpenDecoDesk mark at the top of the
window (`icons/mark-24.png`, and `icons/mark-48.png` for high-density screens) is the plain mark, without
the folder: the OpenDecoDesk website's 32 px favicon drawn at 24 and 48 px.

## How it talks to the machines
Discovery is a UDP broadcast to port 23; everything else is framed TCP on port 6000
(`FA 01 <len> <body> <xor>`). [PROTOCOL.md](PROTOCOL.md) has the full, reverse-engineered
reference; `machine_files/protocol.py` is the implementation.

SmartStitch and Raynen are their owners' brands; this project isn't affiliated with or endorsed by either.

## Licence
[GNU AGPL-3.0](LICENSE).
