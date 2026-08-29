"""
Floating "SCAN" button (always on top of all windows)
========================================================
A tiny native widget that floats above every window on your desktop.
Click it to scan the target app and pop up a QR code with matched words.

Runs ON WINDOWS, on the same PC as the target app.

INSTALL:
    pip install pywinauto qrcode[pil] pillow
    (tkinter ships with standard Python on Windows -- nothing extra needed)

RUN:
    python floating_scan_button.py

Drag: right-click and drag the button to reposition it.
Click (left): triggers a scan and shows the QR popup.
"""

import re
import tkinter as tk
from tkinter import messagebox

import qrcode
from PIL import ImageTk

from pywinauto import Application
from pywinauto.findwindows import ElementNotFoundError

# ============================================================
# CONFIG -- same settings as app.py, edit for your app
# ============================================================
APP_WINDOW_TITLE_REGEX = r".*ShipBob BackOffice App.*"
TARGET_TAB_NAME = None          # e.g. "Orders", or None if no tab switch needed
KEYWORDS = None  # exact words to look for
EXTRACT_REGEX = r"Tracking:\s*([A-Z0-9]+)"            # or a regex pattern instead of KEYWORDS

# ============================================================
# Scanning logic (identical to app.py)
# ============================================================

def read_app_text() -> str:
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

QR_POPUP_AUTO_CLOSE_SECONDS = 5


def show_qr_popup(root, pil_image, matches_text):
    popup = tk.Toplevel(root)
    popup.title("Scan Result")
    popup.attributes("-topmost", True)

    # Convert from the QR library's 1-bit image mode to RGB -- some Tk
    # builds (notably macOS's deprecated system Tk) render 1-bit images
    # as blank, so this avoids that.
    display_image = pil_image.convert("RGB").resize((260, 260))
    tkimg = ImageTk.PhotoImage(display_image)
    label_img = tk.Label(popup, image=tkimg)
    label_img.image = tkimg  # keep a reference so it isn't garbage collected
    label_img.pack(padx=10, pady=10)

    label_text = tk.Label(popup, text=matches_text, wraplength=260, justify="center")
    label_text.pack(pady=(0, 10))

    seconds_left = QR_POPUP_AUTO_CLOSE_SECONDS
    countdown_label = tk.Label(
        popup,
        text=f"Closing in {seconds_left} seconds...",
        fg="gray",
    )
    countdown_label.pack(pady=(0, 6))

    def close_popup():
        if popup.winfo_exists():
            popup.destroy()

    def tick():
        nonlocal seconds_left
        if not popup.winfo_exists():
            return
        seconds_left -= 1
        if seconds_left <= 0:
            close_popup()
            return
        countdown_label.config(text=f"Closing in {seconds_left} seconds...")
        popup.after(1000, tick)

    tk.Button(popup, text="Close", command=close_popup).pack(pady=(0, 10))
    popup.after(1000, tick)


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
    root.geometry("100x50+50+50")     # small, near top-left corner initially

    btn = tk.Button(
        root,
        text="SCAN",
        font=("Segoe UI", 12, "bold"),
        bg="#2d6cdf",
        fg="white",
        relief="raised",
        command=lambda: on_scan_click(root),
    )
    btn.pack(fill="both", expand=True)

    # Reposition by right-click-dragging (left click is reserved for scanning)
    def start_move(event):
        root._drag_x = event.x
        root._drag_y = event.y

    def do_move(event):
        x = root.winfo_pointerx() - root._drag_x
        y = root.winfo_pointery() - root._drag_y
        root.geometry(f"+{x}+{y}")

    btn.bind("<ButtonPress-3>", start_move)
    btn.bind("<B3-Motion>", do_move)

    root.mainloop()


if __name__ == "__main__":
    main()
