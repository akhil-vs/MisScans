"""
Floating "SCAN" button (always on top of all windows)
========================================================
A tiny native widget that floats above every window on your desktop.
Click it to scan the target app and pop up a QR code with matched words.

"+ QR" adds custom QR panels as their own always-on-top windows
(title + payload text). They start stacked on the right and can be
click-dragged independently. Saved to saved_qrs.json next to this script.

Runs ON WINDOWS, on the same PC as the target app.

INSTALL:
    pip install pywinauto qrcode[pil] pillow
    (tkinter ships with standard Python on Windows -- nothing extra needed)

RUN:
    python floating_scan_button.py

Drag SCAN / + QR: right-click and drag the toolbar to reposition it.
Drag any QR box: left-click (or right-click) and drag.
Click SCAN: triggers a scan and shows the tracking QR popup.
The popup auto-closes after a custom countdown (default 3 seconds);
use - / + on the toolbar or popup, or click the number to type a value.
The chosen delay is kept until you change it again or the application exits.
"""

import json
import re
import tkinter as tk
import uuid
from pathlib import Path
from tkinter import messagebox

import qrcode
from PIL import ImageTk

try:
    from pywinauto import Application
    from pywinauto.findwindows import ElementNotFoundError
except ImportError:  # pywinauto is Windows-only
    Application = None

    class ElementNotFoundError(Exception):
        """Raised when the target app window cannot be found."""

# ============================================================
# CONFIG -- same settings as app.py, edit for your app
# ============================================================
APP_WINDOW_TITLE_REGEX = r".*ShipBob BackOffice App.*"
TARGET_TAB_NAME = None          # e.g. "Orders", or None if no tab switch needed
KEYWORDS = None  # exact words to look for
EXTRACT_REGEX = r"Tracking:\s*([A-Z0-9]+)"            # or a regex pattern instead of KEYWORDS

SAVED_QRS_PATH = Path(__file__).resolve().parent / "saved_qrs.json"
QR_PANEL_WIDTH = 220
QR_PANEL_HEIGHT = 330
QR_PANEL_QR_SIZE = 180
QR_PANEL_MARGIN = 16
QR_PANEL_STACK_STEP = 48
DEFAULT_QR_POPUP_AUTO_CLOSE_SECONDS = 3
MIN_QR_POPUP_AUTO_CLOSE_SECONDS = 1
MAX_QR_POPUP_AUTO_CLOSE_SECONDS = 600

# Session-only: user-chosen auto-close delay for the tracking QR popup.
_qr_popup_auto_close_seconds = DEFAULT_QR_POPUP_AUTO_CLOSE_SECONDS

_INTERACTIVE_WIDGET_CLASSES = {
    "Button",
    "TButton",
    "Entry",
    "TEntry",
    "Spinbox",
    "TSpinbox",
    "Text",
}


def get_qr_popup_auto_close_seconds():
    return _qr_popup_auto_close_seconds


def set_qr_popup_auto_close_seconds(seconds):
    """Clamp and store the tracking-QR auto-close delay for this session."""
    global _qr_popup_auto_close_seconds
    try:
        value = int(str(seconds).strip())
    except (TypeError, ValueError):
        return _qr_popup_auto_close_seconds
    value = max(MIN_QR_POPUP_AUTO_CLOSE_SECONDS, min(MAX_QR_POPUP_AUTO_CLOSE_SECONDS, value))
    _qr_popup_auto_close_seconds = value
    return value


def commit_auto_close_var(var):
    """Read a StringVar, persist the session delay, and keep the var in sync."""
    value = set_qr_popup_auto_close_seconds(var.get())
    shown = str(value)
    if var.get() != shown:
        var.set(shown)
    return value


# ============================================================
# Scanning logic (identical to app.py)
# ============================================================

def read_app_text() -> str:
    if Application is None:
        raise RuntimeError("Scanning requires pywinauto, which is available on Windows.")

    app = Application(backend="uia").connect(title_re=APP_WINDOW_TITLE_REGEX)
    win = app.window(title_re=APP_WINDOW_TITLE_REGEX)
    win.set_focus()

    if TARGET_TAB_NAME:
        try:
            tab = win.child_window(title=TARGET_TAB_NAME, control_type="TabItem")
            tab.select()
        except ElementNotFoundError:
            pass

    collected = []
    for ctrl in win.descendants():
        try:
            txt = ctrl.window_text()
            if txt:
                collected.append(txt)
        except Exception:
            continue
    return "\n".join(collected)


def extract_matches(full_text: str):
    if EXTRACT_REGEX:
        return re.findall(EXTRACT_REGEX, full_text)
    lower = full_text.lower()
    return [kw for kw in KEYWORDS if kw.lower() in lower]


def make_qr_image(payload: str):
    return qrcode.make(payload or " ")


# ============================================================
# QR popup window
# ============================================================

def prompt_auto_close_seconds(parent):
    """Dialog to type a custom auto-close delay. Returns the stored seconds, or None if cancelled."""
    result = {"value": None}

    dialog = tk.Toplevel(parent)
    dialog.title("Auto-close")
    dialog.attributes("-topmost", True)
    dialog.transient(parent)
    dialog.resizable(False, False)

    frame = tk.Frame(dialog, padx=12, pady=12)
    frame.pack(fill="both", expand=True)

    tk.Label(
        frame,
        text=f"Currently {get_qr_popup_auto_close_seconds()} seconds.",
    ).grid(row=0, column=0, sticky="w")
    tk.Label(
        frame,
        text="New duration (seconds):",
    ).grid(row=1, column=0, sticky="w", pady=(8, 0))

    seconds_var = tk.StringVar(value="")
    entry = tk.Entry(frame, textvariable=seconds_var, width=8, justify="center")
    entry.grid(row=2, column=0, sticky="ew", pady=(4, 10))

    buttons = tk.Frame(frame)
    buttons.grid(row=3, column=0, sticky="e")

    def on_ok(_event=None):
        raw = str(seconds_var.get()).strip()
        if raw == "":
            result["value"] = get_qr_popup_auto_close_seconds()
            dialog.destroy()
            return
        try:
            int(raw)
        except ValueError:
            messagebox.showwarning(
                "Auto-close",
                "Enter a whole number of seconds.",
                parent=dialog,
            )
            entry.focus_set()
            entry.selection_range(0, "end")
            return
        result["value"] = set_qr_popup_auto_close_seconds(raw)
        dialog.destroy()

    def on_cancel(_event=None):
        dialog.destroy()

    tk.Button(buttons, text="Cancel", command=on_cancel, width=8).pack(side="right")
    tk.Button(buttons, text="OK", command=on_ok, width=8).pack(side="right", padx=(0, 6))

    dialog.protocol("WM_DELETE_WINDOW", on_cancel)
    dialog.bind("<Return>", on_ok)
    dialog.bind("<Escape>", on_cancel)
    dialog.grab_set()
    entry.focus_set()
    entry.selection_range(0, "end")
    dialog.wait_window()
    return result["value"]


def _make_seconds_stepper(parent, var, on_change=None, bg=None, font=None):
    """+/- stepper that works with mouse clicks on borderless always-on-top windows.

    Clicking the number opens a dialog so a custom delay can be typed.
    """
    frame = tk.Frame(parent, bg=bg)

    def sync_var():
        shown = str(get_qr_popup_auto_close_seconds())
        if var.get() != shown:
            var.set(shown)

    def notify():
        if on_change is not None:
            on_change()

    def apply_delta(delta):
        try:
            current = int(str(var.get()).strip())
        except ValueError:
            current = get_qr_popup_auto_close_seconds()
        set_qr_popup_auto_close_seconds(current + delta)
        sync_var()
        notify()

    def edit_custom():
        host = parent.winfo_toplevel()
        value = prompt_auto_close_seconds(host)
        if value is None:
            return
        sync_var()
        notify()

    btn_kwargs = {"width": 2, "takefocus": 0, "relief": "raised"}
    if font is not None:
        btn_kwargs["font"] = font

    minus = tk.Button(frame, text="-", command=lambda: apply_delta(-1), **btn_kwargs)
    minus.pack(side="left")

    value_kwargs = {"textvariable": var, "width": 4, "takefocus": 0, "relief": "ridge", "command": edit_custom}
    if font is not None:
        value_kwargs["font"] = font
    value_btn = tk.Button(frame, **value_kwargs)
    value_btn.pack(side="left", padx=2)

    plus = tk.Button(frame, text="+", command=lambda: apply_delta(1), **btn_kwargs)
    plus.pack(side="left")
    return frame


def show_qr_popup(root, pil_image, matches_text):
    popup = tk.Toplevel(root)
    popup.overrideredirect(True)
    popup.attributes("-topmost", True)

    auto_close_var = getattr(root, "auto_close_var", None)
    if auto_close_var is None:
        auto_close_var = tk.StringVar(value=str(get_qr_popup_auto_close_seconds()))
        root.auto_close_var = auto_close_var
    else:
        auto_close_var.set(str(get_qr_popup_auto_close_seconds()))

    outer = tk.Frame(popup, bg="#c5c5c5", bd=1, relief="raised")
    outer.pack(fill="both", expand=True)

    body = tk.Frame(outer, bg="#f4f4f4")
    body.pack(fill="both", expand=True, padx=1, pady=1)

    title_label = tk.Label(
        body,
        text="Scan Result",
        font=("Segoe UI", 10, "bold"),
        bg="#2d6cdf",
        fg="white",
        anchor="w",
        padx=8,
        pady=4,
        cursor="fleur",
    )
    title_label.pack(fill="x")

    # Convert from the QR library's 1-bit image mode to RGB -- some Tk
    # builds (notably macOS's deprecated system Tk) render 1-bit images
    # as blank, so this avoids that.
    display_image = pil_image.convert("RGB").resize((260, 260))
    tkimg = ImageTk.PhotoImage(display_image)
    label_img = tk.Label(body, image=tkimg, bg="#f4f4f4", cursor="fleur")
    label_img.image = tkimg  # keep a reference so it isn't garbage collected
    label_img.pack(padx=10, pady=10)

    label_text = tk.Label(
        body,
        text=matches_text,
        wraplength=260,
        justify="center",
        bg="#f4f4f4",
        cursor="fleur",
    )
    label_text.pack(pady=(0, 8))

    duration_row = tk.Frame(body, bg="#f4f4f4")
    duration_row.pack(pady=(0, 4))
    tk.Label(duration_row, text="Auto-close", bg="#f4f4f4").pack(side="left")

    def on_seconds_changed():
        seconds_left[0] = get_qr_popup_auto_close_seconds()
        render_countdown()

    seconds_left = [get_qr_popup_auto_close_seconds()]
    countdown_label = tk.Label(
        body,
        text=f"Closing in {seconds_left[0]} seconds...",
        fg="gray",
        bg="#f4f4f4",
    )

    stepper = _make_seconds_stepper(
        duration_row, auto_close_var, on_change=on_seconds_changed, bg="#f4f4f4"
    )
    stepper.pack(side="left", padx=4)
    tk.Label(duration_row, text="seconds", bg="#f4f4f4").pack(side="left")

    countdown_label.pack(pady=(0, 6))

    def close_popup():
        if popup.winfo_exists():
            popup.destroy()

    def render_countdown():
        n = seconds_left[0]
        unit = "second" if n == 1 else "seconds"
        countdown_label.config(text=f"Closing in {n} {unit}...")

    def tick():
        if not popup.winfo_exists():
            return
        seconds_left[0] -= 1
        if seconds_left[0] <= 0:
            close_popup()
            return
        render_countdown()
        popup.after(1000, tick)

    tk.Button(body, text="Close", command=close_popup).pack(pady=(0, 10))

    def start_move(event):
        popup._drag_start_x = event.x_root
        popup._drag_start_y = event.y_root
        popup._win_start_x = popup.winfo_x()
        popup._win_start_y = popup.winfo_y()
        popup.lift()

    def do_move(event):
        x = popup._win_start_x + (event.x_root - popup._drag_start_x)
        y = popup._win_start_y + (event.y_root - popup._drag_start_y)
        popup.geometry(f"+{x}+{y}")

    _bind_window_drag(popup, start_move, do_move)

    popup.update_idletasks()
    # Sit beside the SCAN toolbar so the tracking QR is on the left of the screen.
    px = root.winfo_x() + root.winfo_width() + 12
    py = root.winfo_y()
    popup.geometry(f"+{px}+{py}")
    popup.after(1000, tick)


# ============================================================
# Custom floating QR panels
# ============================================================

def prompt_qr_fields(parent, title="", text=""):
    """Modal dialog for title + payload. Returns (title, text) or None."""
    result = {"value": None}

    dialog = tk.Toplevel(parent)
    dialog.title("QR details")
    dialog.attributes("-topmost", True)
    dialog.transient(parent)
    dialog.resizable(False, False)

    frame = tk.Frame(dialog, padx=12, pady=12)
    frame.pack(fill="both", expand=True)

    tk.Label(frame, text="Title").grid(row=0, column=0, sticky="w")
    title_var = tk.StringVar(value=title)
    title_entry = tk.Entry(frame, textvariable=title_var, width=36)
    title_entry.grid(row=1, column=0, sticky="ew", pady=(0, 8))

    tk.Label(frame, text="Text (encoded in the QR)").grid(row=2, column=0, sticky="w")
    text_box = tk.Text(frame, width=36, height=4, wrap="word")
    text_box.insert("1.0", text)
    text_box.grid(row=3, column=0, sticky="ew", pady=(0, 10))

    buttons = tk.Frame(frame)
    buttons.grid(row=4, column=0, sticky="e")

    def on_ok():
        payload = text_box.get("1.0", "end-1c").strip()
        if not payload:
            messagebox.showwarning("QR details", "Text is required — it becomes the QR code.", parent=dialog)
            return
        heading = title_var.get().strip() or "QR"
        result["value"] = (heading, payload)
        dialog.destroy()

    def on_cancel():
        dialog.destroy()

    tk.Button(buttons, text="Cancel", command=on_cancel, width=8).pack(side="right")
    tk.Button(buttons, text="Save", command=on_ok, width=8).pack(side="right", padx=(0, 6))

    dialog.protocol("WM_DELETE_WINDOW", on_cancel)
    dialog.grab_set()
    title_entry.focus_set()
    dialog.wait_window()
    return result["value"]


def _is_interactive_widget(widget):
    return widget.winfo_class() in _INTERACTIVE_WIDGET_CLASSES


def _bind_right_drag(widget, on_start, on_move, on_end=None):
    widget.bind("<ButtonPress-3>", on_start)
    widget.bind("<B3-Motion>", on_move)
    if on_end is not None:
        widget.bind("<ButtonRelease-3>", on_end)
    for child in widget.winfo_children():
        _bind_right_drag(child, on_start, on_move, on_end)


def _bind_window_drag(widget, on_start, on_move, on_end=None):
    """Left-click drag on chrome; right-click drag everywhere, including buttons."""
    if not _is_interactive_widget(widget):
        widget.bind("<ButtonPress-1>", on_start)
        widget.bind("<B1-Motion>", on_move)
        if on_end is not None:
            widget.bind("<ButtonRelease-1>", on_end)
    widget.bind("<ButtonPress-3>", on_start)
    widget.bind("<B3-Motion>", on_move)
    if on_end is not None:
        widget.bind("<ButtonRelease-3>", on_end)
    for child in widget.winfo_children():
        _bind_window_drag(child, on_start, on_move, on_end)


class QrPanel:
    def __init__(self, root, record, manager):
        self.record = record
        self.manager = manager
        self.tkimg = None

        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.geometry(
            f"{QR_PANEL_WIDTH}x{QR_PANEL_HEIGHT}+{int(record['x'])}+{int(record['y'])}"
        )

        outer = tk.Frame(self.win, bg="#c5c5c5", bd=1, relief="raised")
        outer.pack(fill="both", expand=True)

        body = tk.Frame(outer, bg="#f4f4f4")
        body.pack(fill="both", expand=True, padx=1, pady=1)

        self.title_label = tk.Label(
            body,
            text="",
            font=("Segoe UI", 10, "bold"),
            bg="#2d6cdf",
            fg="white",
            anchor="w",
            padx=8,
            pady=4,
        )
        self.title_label.pack(fill="x")

        self.img_label = tk.Label(body, bg="#f4f4f4")
        self.img_label.pack(padx=10, pady=(10, 6))

        self.text_label = tk.Label(
            body,
            text="",
            wraplength=QR_PANEL_QR_SIZE,
            justify="center",
            bg="#f4f4f4",
            font=("Segoe UI", 9),
        )
        self.text_label.pack(padx=10, pady=(0, 8))

        actions = tk.Frame(body, bg="#f4f4f4")
        actions.pack(pady=(0, 10))
        tk.Button(actions, text="Edit", width=8, command=self._on_edit).pack(side="left", padx=4)
        tk.Button(actions, text="Remove", width=8, command=self._on_remove).pack(side="left", padx=4)

        self.title_label.config(cursor="fleur")
        self.img_label.config(cursor="fleur")
        self.text_label.config(cursor="fleur")
        self._refresh_content()
        self._bind_drag()

    def _refresh_content(self):
        self.title_label.config(text=self.record["title"])
        self.text_label.config(text=self.record["text"])
        pil_image = make_qr_image(self.record["text"])
        display_image = pil_image.convert("RGB").resize((QR_PANEL_QR_SIZE, QR_PANEL_QR_SIZE))
        self.tkimg = ImageTk.PhotoImage(display_image)
        self.img_label.config(image=self.tkimg)

    def _bind_drag(self):
        def start_move(event):
            self._drag_start_x = event.x_root
            self._drag_start_y = event.y_root
            self._win_start_x = self.win.winfo_x()
            self._win_start_y = self.win.winfo_y()
            self.win.lift()

        def do_move(event):
            x = self._win_start_x + (event.x_root - self._drag_start_x)
            y = self._win_start_y + (event.y_root - self._drag_start_y)
            self.win.geometry(f"+{x}+{y}")

        def end_move(_event):
            self.record["x"] = self.win.winfo_x()
            self.record["y"] = self.win.winfo_y()
            self.manager.save()

        _bind_window_drag(self.win, start_move, do_move, end_move)

    def _on_edit(self):
        fields = prompt_qr_fields(self.win, self.record["title"], self.record["text"])
        if not fields:
            return
        title, text = fields
        self.record["title"] = title
        self.record["text"] = text
        self._refresh_content()
        self.manager.save()

    def _on_remove(self):
        self.manager.remove(self.record["id"])

    def destroy(self):
        self.win.destroy()


class QrPanelManager:
    def __init__(self, root):
        self.root = root
        self.panels = {}

    def add_from_dialog(self):
        fields = prompt_qr_fields(self.root)
        if not fields:
            return
        title, text = fields
        x, y = self.next_slot()
        record = {
            "id": uuid.uuid4().hex,
            "title": title,
            "text": text,
            "x": x,
            "y": y,
        }
        self._spawn(record)
        self.save()

    def remove(self, panel_id):
        panel = self.panels.pop(panel_id, None)
        if panel is None:
            return
        panel.destroy()
        self.save()

    def next_slot(self):
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        x = screen_w - QR_PANEL_WIDTH - QR_PANEL_MARGIN
        y = QR_PANEL_MARGIN

        occupied = [(int(p.record["x"]), int(p.record["y"])) for p in self.panels.values()]

        def taken(cx, cy):
            return any(abs(cx - ox) < 30 and abs(cy - oy) < 30 for ox, oy in occupied)

        for _ in range(200):
            if not taken(x, y) and y + QR_PANEL_HEIGHT <= screen_h - QR_PANEL_MARGIN:
                return x, y
            y += QR_PANEL_STACK_STEP
            if y + QR_PANEL_HEIGHT > screen_h - QR_PANEL_MARGIN:
                y = QR_PANEL_MARGIN
                x -= QR_PANEL_WIDTH + QR_PANEL_MARGIN
                if x < QR_PANEL_MARGIN:
                    x = QR_PANEL_MARGIN
        return x, y

    def _spawn(self, record):
        self.panels[record["id"]] = QrPanel(self.root, record, self)

    def save(self):
        data = [
            {
                "id": panel.record["id"],
                "title": panel.record["title"],
                "text": panel.record["text"],
                "x": int(panel.record["x"]),
                "y": int(panel.record["y"]),
            }
            for panel in self.panels.values()
        ]
        try:
            SAVED_QRS_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")
        except OSError as exc:
            messagebox.showerror("Save Error", f"Could not save QR panels:\n{exc}")

    def restore(self):
        if not SAVED_QRS_PATH.exists():
            return
        try:
            raw = json.loads(SAVED_QRS_PATH.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if not isinstance(raw, list):
            return
        for item in raw:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title") or "QR")
            text = str(item.get("text") or "").strip()
            if not text:
                continue
            try:
                x = int(item["x"])
                y = int(item["y"])
            except (KeyError, TypeError, ValueError):
                x, y = self.next_slot()
            record = {
                "id": str(item.get("id") or uuid.uuid4().hex),
                "title": title,
                "text": text,
                "x": x,
                "y": y,
            }
            if record["id"] in self.panels:
                record["id"] = uuid.uuid4().hex
            self._spawn(record)


# ============================================================
# Floating button
# ============================================================

def on_scan_click(root):
    try:
        full_text = read_app_text()
        matches = extract_matches(full_text)
        matches_text = "Matches: " + (", ".join(matches) if matches else "(none found)")
        qr_img = make_qr_image(", ".join(matches))
        show_qr_popup(root, qr_img, matches_text)
    except ElementNotFoundError:
        messagebox.showerror("Scan Error", "App window not found. Is it open?")
    except Exception as e:
        messagebox.showerror("Scan Error", f"{e}")


def main():
    root = tk.Tk()
    root.overrideredirect(True)       # no title bar / borders
    root.attributes("-topmost", True) # stay above every window
    root.geometry("240x78+50+50")     # SCAN + QR + auto-close, near top-left

    auto_close_var = tk.StringVar(value=str(get_qr_popup_auto_close_seconds()))
    root.auto_close_var = auto_close_var

    manager = QrPanelManager(root)

    chrome = tk.Frame(root)
    chrome.pack(fill="both", expand=True)

    bar = tk.Frame(chrome)
    bar.pack(fill="both", expand=True)

    btn = tk.Button(
        bar,
        text="SCAN",
        font=("Segoe UI", 12, "bold"),
        bg="#2d6cdf",
        fg="white",
        relief="raised",
        command=lambda: on_scan_click(root),
    )
    btn.pack(side="left", fill="both", expand=True)

    add_btn = tk.Button(
        bar,
        text="+ QR",
        font=("Segoe UI", 12, "bold"),
        bg="#1a7f4c",
        fg="white",
        relief="raised",
        command=manager.add_from_dialog,
    )
    add_btn.pack(side="left", fill="both", expand=True)

    settings = tk.Frame(chrome, bg="#ececec")
    settings.pack(fill="x")
    tk.Label(
        settings,
        text="Close",
        font=("Segoe UI", 8),
        bg="#ececec",
    ).pack(side="left", padx=(6, 2), pady=3)
    close_stepper = _make_seconds_stepper(
        settings, auto_close_var, bg="#ececec", font=("Segoe UI", 8)
    )
    close_stepper.pack(side="left", pady=3)
    tk.Label(
        settings,
        text="sec",
        font=("Segoe UI", 8),
        bg="#ececec",
    ).pack(side="left", padx=(2, 6), pady=3)

    # Reposition by right-click-dragging (left click is reserved for scanning / add / seconds)
    def start_move(event):
        root._drag_start_x = event.x_root
        root._drag_start_y = event.y_root
        root._win_start_x = root.winfo_x()
        root._win_start_y = root.winfo_y()

    def do_move(event):
        x = root._win_start_x + (event.x_root - root._drag_start_x)
        y = root._win_start_y + (event.y_root - root._drag_start_y)
        root.geometry(f"+{x}+{y}")

    _bind_right_drag(root, start_move, do_move)

    root.update_idletasks()
    manager.restore()

    root.mainloop()


if __name__ == "__main__":
    main()
