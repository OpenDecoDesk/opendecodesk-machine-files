"""The OpenDecoDesk look for the Tk apps (Machine Files, Thread Charts): the colours, type sizes and
shapes of OpenDecoDesk Stitch Analyzer's page, so the three apps look like one family. The same file is in
each app; change them together.

apply() styles every ttk widget in the window; header() draws the row at the top; AccentButton is the
orange button for the one thing that mustn't be missed (an update).
"""

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

# Stitch Analyzer's light theme (its :root tokens).
BG = "#EEF1F7"
SURFACE = "#FFFFFF"
SURFACE_2 = "#F3F6FB"
BORDER = "#C6D2E2"
TEXT = "#162030"
MUTED = "#587090"
ACCENT = "#B07010"
ACCENT_HOVER = "#C27E16"
ACCENT_DISABLED = "#DCC6A0"
SELECTED = "#F1E5D4"      # the accent at 18% over white: a selected row
DISABLED_TEXT = "#A3B1C4"
RED = "#C94040"
GREEN = "#2A8A60"
# The OpenDecoDesk header, the same in every OpenDecoDesk app.
BRAND_TEXT = "#1F2A44"
BRAND_MUTED = "#6B7280"
# The update button; both carry white text.
ORANGE, ORANGE_DARK = "#C2410C", "#9A3412"


def _family(root):
    return tkfont.nametofont("TkDefaultFont", root=root).actual()["family"]


def fonts(root):
    """The type sizes, in pixels (a negative Tk size) as on the page: body 14, small 13, labels and
    column headings 11 bold, the app's name 16, the update button 15 bold."""
    family = _family(root)
    make = lambda size, weight="normal": tkfont.Font(root, family=family, size=-size, weight=weight)
    return {"body": make(14), "small": make(13), "button": make(13, "bold"), "label": make(11, "bold"),
            "brand": make(16, "bold"), "name": make(16), "version": make(13), "update": make(15, "bold"),
            "section": make(13, "bold")}


def apply(root):
    """Styles the whole window (every ttk widget, and the plain Tk ones that take defaults) -> fonts()."""
    f = fonts(root)
    root._look_fonts = f  # kept, or Tk drops them
    root.configure(background=BG)
    for pattern, value in (("*Toplevel.background", BG), ("*Canvas.background", SURFACE),
                           ("*Listbox.background", SURFACE), ("*Listbox.foreground", TEXT),
                           ("*TCombobox*Listbox.selectBackground", SELECTED),
                           ("*TCombobox*Listbox.selectForeground", TEXT), ("*TCombobox*Listbox.font", f["body"])):
        root.option_add(pattern, value)
    s = ttk.Style(root)
    s.theme_use("clam")  # the one built-in theme whose colours can all be set, on every system
    s.configure(".", background=BG, foreground=TEXT, font=f["body"], bordercolor=BORDER, lightcolor=BG,
                darkcolor=BG, troughcolor=BG, focuscolor=ACCENT, selectbackground=SELECTED,
                selectforeground=TEXT, insertcolor=TEXT, arrowcolor=MUTED)
    s.map(".", foreground=[("disabled", DISABLED_TEXT)])
    s.configure("TLabel", background=BG, foreground=TEXT)
    s.configure("Muted.TLabel", foreground=MUTED, font=f["small"])
    s.configure("Section.TLabel", foreground=MUTED, font=f["label"])  # give it upper-case text
    s.configure("Error.TLabel", foreground=RED, font=f["small"])
    s.configure("Surface.TFrame", background=SURFACE)
    s.configure("Surface.TLabel", background=SURFACE, foreground=MUTED, font=f["small"])
    s.configure("TSeparator", background=BORDER)

    # Buttons: the page's .btn-secondary; Primary is its .analyze-btn.
    s.configure("TButton", background=SURFACE_2, foreground=TEXT, bordercolor=BORDER, lightcolor=SURFACE_2,
                darkcolor=SURFACE_2, font=f["button"], padding=(14, 6), relief="solid", focusthickness=1)
    s.map("TButton", foreground=[("disabled", DISABLED_TEXT), ("active", ACCENT)],
          bordercolor=[("disabled", BORDER), ("active", ACCENT), ("focus", ACCENT)],
          background=[("pressed", SELECTED), ("active", SURFACE)],
          lightcolor=[("pressed", SELECTED), ("active", SURFACE)], darkcolor=[("pressed", SELECTED), ("active", SURFACE)])
    s.configure("Primary.TButton", background=ACCENT, foreground="white", bordercolor=ACCENT, lightcolor=ACCENT,
                darkcolor=ACCENT, padding=(16, 7))
    s.map("Primary.TButton", foreground=[("disabled", "white"), ("active", "white")],
          background=[("disabled", ACCENT_DISABLED), ("active", ACCENT_HOVER)],
          bordercolor=[("disabled", ACCENT_DISABLED), ("active", ACCENT_HOVER)],
          lightcolor=[("disabled", ACCENT_DISABLED), ("active", ACCENT_HOVER)],
          darkcolor=[("disabled", ACCENT_DISABLED), ("active", ACCENT_HOVER)])

    # Typing boxes and pickers: the page's .ctrl-select.
    for name in ("TEntry", "TCombobox", "TSpinbox"):
        s.configure(name, fieldbackground=SURFACE, background=SURFACE_2, bordercolor=BORDER, lightcolor=SURFACE,
                    darkcolor=SURFACE, padding=(8, 5), arrowsize=14)
        s.map(name, bordercolor=[("focus", ACCENT)], lightcolor=[("focus", ACCENT)],
              fieldbackground=[("readonly", SURFACE), ("disabled", SURFACE_2)],
              selectbackground=[("readonly", SURFACE)], selectforeground=[("readonly", TEXT)],
              background=[("active", SURFACE)])

    for name in ("TCheckbutton", "TRadiobutton"):
        s.configure(name, background=BG, indicatorbackground=SURFACE, indicatorforeground=ACCENT,
                    indicatormargin=(0, 0, 8, 0), upperbordercolor=BORDER, lowerbordercolor=BORDER)
        s.map(name, background=[("active", BG)], indicatorbackground=[("selected", ACCENT), ("pressed", SELECTED)],
              indicatorforeground=[("selected", "white")])

    # Lists: the page's .data-table.
    row = max(f["body"].metrics("linespace") + 12, 26)
    s.configure("Treeview", background=SURFACE, fieldbackground=SURFACE, foreground=TEXT, bordercolor=BORDER,
                lightcolor=BORDER, darkcolor=BORDER, rowheight=row, font=f["body"])
    s.map("Treeview", background=[("selected", SELECTED)], foreground=[("selected", TEXT)])
    s.configure("Treeview.Heading", background=SURFACE, foreground=MUTED, font=f["label"], relief="flat",
                padding=(8, 7), bordercolor=BORDER, lightcolor=SURFACE, darkcolor=BORDER)
    s.map("Treeview.Heading", background=[("active", SURFACE_2)], foreground=[("active", TEXT)],
          lightcolor=[("active", SURFACE_2)])
    s.configure("TScrollbar", background=SURFACE_2, troughcolor=SURFACE, bordercolor=BORDER, lightcolor=SURFACE_2,
                darkcolor=SURFACE_2, arrowcolor=MUTED, gripcount=0)
    s.map("TScrollbar", background=[("active", BORDER)])
    return f


def header(root, name, version, mark=None):
    """The row at the top, the same in every OpenDecoDesk app: the mark, "OpenDecoDesk" in bold, the app's
    name, its version; then a line under it. Put it in the window's row 0 (the line takes row 1) ->
    (the row's frame, the version's label). Column 5 of the frame, at the right-hand end, is free (the
    update button goes there)."""
    f = root._look_fonts
    head = ttk.Frame(root, padding=(24, 10))
    head.grid(row=0, column=0, sticky="ew")
    if mark is not None:
        ttk.Label(head, image=mark).grid(row=0, column=0, padx=(0, 10))
    ttk.Label(head, text="OpenDecoDesk", font=f["brand"], foreground=BRAND_TEXT).grid(row=0, column=1)
    ttk.Label(head, text=" " + name, font=f["name"], foreground=BRAND_TEXT).grid(row=0, column=2)
    version_label = ttk.Label(head, text=version, font=f["version"], foreground=BRAND_MUTED)
    version_label.grid(row=0, column=3, padx=(8, 0))
    head.columnconfigure(4, weight=1)
    head.rowconfigure(0, minsize=32)
    tk.Frame(root, height=1, background=BORDER).grid(row=1, column=0, sticky="ew")
    return head, version_label


class AccentButton(tk.Label):
    """A solid orange button with white text, for the one thing that mustn't be missed. Drawn from a
    label: a Mac's own buttons (ttk or tk) can't be coloured. Works like a ttk button: click, or Tab to
    it and press Space or Return; state() and instate() disable it."""

    def __init__(self, parent, command, **kw):
        super().__init__(parent, background=ORANGE, foreground="white", padx=18, pady=8, cursor="hand2",
                         takefocus=True, highlightthickness=2, highlightcolor=BRAND_TEXT,
                         highlightbackground=ORANGE, **kw)
        self._command = command
        self._disabled = False
        self.bind("<Enter>", lambda e: self._paint(ORANGE_DARK))
        self.bind("<Leave>", lambda e: self._paint(ORANGE))
        for event in ("<ButtonRelease-1>", "<Return>", "<space>"):
            self.bind(event, self._activated)

    def _activated(self, event):
        # A press dragged off the button before letting go doesn't count.
        if event.type == tk.EventType.ButtonRelease and not (
                0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height()):
            return
        self.invoke()

    def _paint(self, colour):
        colour = BRAND_MUTED if self._disabled else colour
        self.configure(background=colour, highlightbackground=colour)

    def invoke(self):
        if not self._disabled:
            self._command()

    def state(self, flags):
        self._disabled = "disabled" in flags
        self.configure(cursor="" if self._disabled else "hand2")
        self._paint(ORANGE)

    def instate(self, flags):
        return all(self._disabled == (f == "disabled") for f in flags)
