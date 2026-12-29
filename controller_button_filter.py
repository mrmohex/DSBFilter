"""
PS4 USB Button Filter - HID edition
Windows 10/11. Reads DualShock 4 USB HID reports directly and forwards
filtered controls to a virtual Xbox 360 controller using ViGEmBus/vgamepad.

Install:
    py -m pip install hidapi vgamepad
Requires the ViGEmBus driver already installed.
Close other controller remappers while testing.
"""

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import threading
import time
import os
import subprocess
import sys

try:
    import hid
    import vgamepad as vg
except ImportError as exc:
    raise SystemExit(
        "Missing packages. Run:\n"
        "py -m pip install hidapi vgamepad\n\n"
        f"Details: {exc}"
    )

HIDHIDE_CLI = os.path.join(
    os.environ.get("ProgramFiles", r"C:\Program Files"),
    "Nefarius Software Solutions", "HidHide", "x64", "HidHideCLI.exe")

CONFIG_FILE = os.path.join(os.path.expanduser("~"), ".ps4_button_filter_hidhide.txt")

def load_hidhide_path():
    global HIDHIDE_CLI
    try:
        with open(CONFIG_FILE, encoding="utf-8") as f:
            HIDHIDE_CLI = f.read().strip() or HIDHIDE_CLI
    except OSError:
        pass  # nothing saved yet: keep the default

def hidhide(*args):
    result = subprocess.run(
        [HIDHIDE_CLI, *args], capture_output=True, text=True, timeout=10,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip()
                           or f"HidHideCLI exit code {result.returncode}")
    return result.stdout

SONY_VID = 0x054C
DS4_PIDS = {0x05C4, 0x09CC}  # CUH-ZCT1 and CUH-ZCT2

# DualShock 4 USB input report (report ID 0x01):
# byte 1..4 sticks, byte 5 dpad + face, byte 6 shoulders/options/sticks,
# byte 8..9 analog L2/R2.
B = vg.XUSB_BUTTON
FACE = {
    "Square": (5, 4, B.XUSB_GAMEPAD_X),
    "Cross": (5, 5, B.XUSB_GAMEPAD_A),
    "Circle": (5, 6, B.XUSB_GAMEPAD_B),
    "Triangle": (5, 7, B.XUSB_GAMEPAD_Y),
}
EXTRA = {
    "L1": (6, 0, B.XUSB_GAMEPAD_LEFT_SHOULDER),
    "R1": (6, 1, B.XUSB_GAMEPAD_RIGHT_SHOULDER),
    "L2": (6, 2, None),
    "R2": (6, 3, None),
    "Share": (6, 4, None),
    "Options": (6, 5, B.XUSB_GAMEPAD_START),
    "L3": (6, 6, B.XUSB_GAMEPAD_LEFT_THUMB),
    "R3": (6, 7, B.XUSB_GAMEPAD_RIGHT_THUMB),
}
UP, RIGHT = B.XUSB_GAMEPAD_DPAD_UP, B.XUSB_GAMEPAD_DPAD_RIGHT
DOWN, LEFT = B.XUSB_GAMEPAD_DPAD_DOWN, B.XUSB_GAMEPAD_DPAD_LEFT
DPAD_BITS = {
    0: [UP], 1: [UP, RIGHT], 2: [RIGHT], 3: [RIGHT, DOWN],
    4: [DOWN], 5: [DOWN, LEFT], 6: [LEFT], 7: [LEFT, UP],
}

def stick(v, invert=False):
    x = (int(v) - 128) * 258
    x = max(-32768, min(32767, x))
    return -x if invert else x

def trigger(v):
    return max(0, min(255, int(v)))

class App:
    def __init__(self, root):
        self.root = root
        root.title("Controller Button Filter")
        self.dev = None
        self.pad = None
        self.running = False
        self.stop_event = threading.Event()
        self.disabled = {}
        self.vars = {}
        self.status = tk.StringVar(value="Not connected")
        load_hidhide_path()
        self.set_icon()
        self.build()
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.connect()

    def set_icon(self):
        """Draw the window and taskbar icon in code (red gamepad)."""
        try:  # show our icon on the Windows taskbar instead of Python's
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "ControllerButtonFilter")
        except Exception:
            pass
        def circle(x, y, cx, cy, r):
            return (x - cx) ** 2 + (y - cy) ** 2 <= r * r
        def color(x, y):
            if (13 <= x <= 25 and 27 <= y <= 31) or (17 <= x <= 21 and 23 <= y <= 35):
                return "#141417"  # d-pad
            if any(circle(x, y, cx, cy, 3) for cx, cy in ((44, 23), (39, 29), (49, 29), (44, 35))):
                return "#141417"  # face buttons
            body = (12 <= x <= 51 and 17 <= y <= 40) or any(
                circle(x, y, cx, cy, r) for cx, cy, r in
                ((15, 29, 12), (48, 29, 12), (11, 43, 9), (52, 43, 9)))
            if body:
                return "#f5f5f7"
            return "#e11d2e" if circle(x, y, 31.5, 31.5, 32) else None
        self.icon = tk.PhotoImage(width=64, height=64)
        for y in range(64):
            for x in range(64):
                c = color(x, y)
                if c:
                    self.icon.put(c, (x, y))
        self.root.iconphoto(True, self.icon)

    def build(self):
        BG, CARD, CHIP, LINE = "#08080a", "#141417", "#232328", "#35353d"
        TEXT, MUTED, BLUE, RED = "#f5f5f7", "#9a9aa6", "#e11d2e", "#ffb020"
        root = self.root
        root.configure(bg=BG)
        root.geometry("1060x790")
        root.minsize(1040, 770)
        self.dark_title_bar()

        st = ttk.Style(root)
        st.theme_use("clam")

        def button_style(name, color, hover):
            st.configure(name, background=color, foreground=TEXT, borderwidth=0,
                         relief="flat", padding=(16, 8), font=("Segoe UI Semibold", 10),
                         bordercolor=color, lightcolor=color, darkcolor=color,
                         focuscolor=TEXT)
            st.map(name, background=[("disabled", CARD), ("active", hover)],
                   foreground=[("disabled", "#5b5b66")],
                   bordercolor=[("disabled", LINE)],
                   lightcolor=[("disabled", CARD)], darkcolor=[("disabled", CARD)])

        button_style("Primary.TButton", BLUE, "#ff3347")
        button_style("Ghost.TButton", "#8f1420", BLUE)

        def label(parent, text="", size=10, color=TEXT, bold=False, **kw):
            font = ("Segoe UI Semibold" if bold else "Segoe UI", size)
            return tk.Label(parent, text=text, bg=parent["bg"], fg=color,
                            font=font, justify="left", anchor="w", **kw)

        def card(title, **pack):
            box = tk.Frame(f, bg=CARD, padx=16, pady=12)
            box.pack(fill="x", pady=(0, 10), **pack)
            label(box, title, 11, bold=True).pack(fill="x", pady=(0, 8))
            return box

        f = tk.Frame(root, bg=BG, padx=20, pady=16)
        f.pack(fill="both", expand=True)
        tk.Frame(f, bg=BLUE, height=4).pack(fill="x", pady=(0, 10))
        label(f, "Controller Button Filter", 26, bold=True).pack(fill="x")
        label(f, "Block individual controller buttons over USB",
              color=MUTED).pack(fill="x", pady=(0, 14))

        right = tk.Frame(f, bg=CARD, padx=12, pady=12,
                         highlightthickness=1, highlightbackground=BLUE)
        right.pack(side="right", fill="both", padx=(14, 0))
        label(right, "Live controller", 13, bold=True).pack(fill="x")
        label(right, "Red: pressed and sent.  Amber: blocked.",
              color=MUTED).pack(fill="x")
        self.canvas = tk.Canvas(right, width=520, height=400, bg=CARD,
                                highlightthickness=0)
        self.canvas.pack(expand=True)
        self.draw_pad()

        s = card("Controller")
        ttk.Button(s, text="Refresh", style="Ghost.TButton",
                   command=self.refresh).pack(side="right")
        label(s, textvariable=self.status, color=MUTED,
              wraplength=360).pack(side="left", fill="x", expand=True)

        h = card("HidHide location")
        ttk.Button(h, text="Browse...", style="Ghost.TButton",
                   command=self.choose_hidhide).pack(side="right")
        self.hidhide_text = tk.StringVar(value=HIDHIDE_CLI)
        label(h, textvariable=self.hidhide_text, size=9, color=MUTED,
              wraplength=340).pack(side="left", fill="x", expand=True)

        b = card("Buttons")
        label(b, "Click a button to block it. Amber means blocked.",
              color=MUTED).pack(fill="x", pady=(0, 8))
        grid = tk.Frame(b, bg=CARD)
        grid.pack(fill="x")
        icons = {"Square": "\u25a1  ", "Cross": "\u2715  ",
                 "Circle": "\u25cb  ", "Triangle": "\u25b3  "}
        for i, name in enumerate(list(FACE) + list(EXTRA)):
            v = tk.BooleanVar(value=False)
            self.vars[name] = v
            self.disabled[name] = False
            tk.Checkbutton(
                grid, text=icons.get(name, "") + name, variable=v,
                indicatoron=False, bg=CHIP, fg=TEXT, selectcolor="#a86b00",
                activebackground=LINE, activeforeground=TEXT,
                relief="flat", offrelief="flat", overrelief="flat", bd=0,
                highlightthickness=2, highlightbackground=CARD,
                highlightcolor=BLUE, font=("Segoe UI", 10), pady=7,
                cursor="hand2",
                command=lambda n=name, var=v: self.set_disabled(n, var.get())
            ).grid(row=i // 4, column=i % 4, sticky="ew", padx=2, pady=2)
        for col in range(4):
            grid.columnconfigure(col, weight=1, uniform="chip")
        bar = tk.Frame(b, bg=CARD)
        bar.pack(fill="x", pady=(10, 0))
        ttk.Button(bar, text="Disable all", style="Ghost.TButton",
                   command=self.disable_all).pack(side="left")
        ttk.Button(bar, text="Enable all", style="Ghost.TButton",
                   command=self.enable_all).pack(side="left", padx=8)

        c = card("Virtual Xbox 360 controller")
        self.start_btn = ttk.Button(c, text="Start filtering",
                                    style="Primary.TButton", command=self.start)
        self.start_btn.pack(side="left")
        self.stop_btn = ttk.Button(c, text="Stop safely", style="Ghost.TButton",
                                   command=self.stop, state="disabled")
        self.stop_btn.pack(side="left", padx=8)

        label(f, "Do not hide the physical controller yet. Verify this virtual pad first.",
              9, "#f0b35b", wraplength=520).pack(side="bottom", fill="x")
        self.tick()

    def draw_pad(self):
        c = self.canvas
        self.parts, self.knobs, self.shown = {}, {}, None
        self.state = (frozenset(), 8, 0, 0, 0, 0, 0, 0)
        edge = "#4a4a55"
        def oval(x, y, r, **kw):
            return c.create_oval(x - r, y - r, x + r, y + r, **kw)
        def part(name, item, text=None, x=0, y=0):
            self.parts[name] = item
            if text:
                c.create_text(x, y, text=text, fill="#f5f5f7",
                              font=("Segoe UI Semibold", 11))
        # triggers and bumpers (PS4 names)
        for name, x in (("L2", 140), ("R2", 380)):
            part(name, c.create_rectangle(x - 40, 14, x + 40, 46, fill="#232328",
                                          outline=edge), name, x, 30)
        for name, x in (("L1", 140), ("R1", 380)):
            part(name, c.create_rectangle(x - 58, 54, x + 58, 80, fill="#232328",
                                          outline=edge), name, x, 67)
        body = [150,88, 210,100, 310,100, 370,88, 438,106, 474,170, 506,300,
                490,368, 446,376, 390,310, 338,284, 182,284, 130,310, 74,376,
                30,368, 14,300, 46,170, 82,106]
        c.create_polygon(body, smooth=True, fill="#1c1c21", outline="#e11d2e", width=3)
        for name, x, y in (("L3", 120, 160), ("R3", 325, 238)):
            oval(x, y, 40, fill="#0d0d10", outline=edge, width=2)
            knob = oval(x, y, 25, fill="#2d2d34", outline=edge, width=2)
            label = c.create_text(x, y, text=name, fill="#f5f5f7")
            self.parts[name] = knob
            self.knobs[name] = (knob, label, x, y)
        for name, x, y in (("Share", 225, 160), ("Options", 295, 160)):
            part(name, oval(x, y, 14, fill="#232328", outline=edge))
            c.create_text(x, y + 26, text=name, fill="#9a9aa6")
        for name, key, x, y in (("Triangle", "Y", 400, 130), ("Square", "X", 368, 162),
                                ("Circle", "B", 432, 162), ("Cross", "A", 400, 194)):
            part(name, oval(x, y, 17, fill="#232328", outline=edge, width=2), key, x, y)
        for name, dx, dy in (("up", 0, -1), ("right", 1, 0), ("down", 0, 1), ("left", -1, 0)):
            x, y = 195 + dx * 25, 238 + dy * 25
            part(name, c.create_rectangle(x - 13, y - 13, x + 13, y + 13,
                                          fill="#232328", outline=edge))
        c.create_rectangle(182, 225, 208, 251, fill="#232328", outline="")

    def tick(self):
        now = (self.state, tuple(self.disabled.values()))
        if now != self.shown:
            self.shown = now
            pressed, dpad, lx, ly, rx, ry, lt, rt = self.state
            on = set(pressed)
            if lt > 20:
                on.add("L2")
            if rt > 20:
                on.add("R2")
            for i, name in enumerate(("up", "right", "down", "left")):
                if dpad < 8 and dpad in ((i * 2 - 1) % 8, i * 2, i * 2 + 1):
                    on.add(name)
            for name, item in self.parts.items():
                if self.disabled.get(name):
                    fill = "#ffb020" if name in on else "#6b4a10"
                else:
                    fill = "#ff2b40" if name in on else "#232328"
                self.canvas.itemconfig(item, fill=fill)
            for name, vx, vy in (("L3", lx, ly), ("R3", rx, ry)):
                knob, text, x, y = self.knobs[name]
                x, y = x + vx * 15 / 32768, y - vy * 15 / 32768
                self.canvas.coords(knob, x - 25, y - 25, x + 25, y + 25)
                self.canvas.coords(text, x, y)
        self.root.after(16, self.tick)

    def dark_title_bar(self):
        try:  # Windows only; ignored elsewhere
            import ctypes
            self.root.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id())
            on = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, 20, ctypes.byref(on), ctypes.sizeof(on))
        except Exception:
            pass

    def set_disabled(self, name, val):
        self.disabled[name] = bool(val)

    def disable_all(self):
        for n, v in self.vars.items():
            v.set(True)
            self.disabled[n] = True

    def enable_all(self):
        for n, v in self.vars.items():
            v.set(False)
            self.disabled[n] = False

    def find_device(self):
        found = []
        for d in hid.enumerate(SONY_VID, 0):
            if d.get("product_id") in DS4_PIDS and d.get("usage_page") in (0x01, 0xFF00, None):
                found.append(d)
        if not found:
            for d in hid.enumerate(SONY_VID, 0):
                if d.get("product_id") in DS4_PIDS:
                    found.append(d)
        return found[0] if found else None

    def connect(self):
        if self.running:
            messagebox.showinfo("Stop filtering first", "Stop filtering before refreshing the controller.")
            return
        try:
            info = self.find_device()
            if not info:
                self.status.set("DualShock 4 USB device not found. Reconnect USB and refresh.")
                return
            if self.dev:
                self.dev.close()
            self.dev = hid.device()
            self.dev.open_path(info["path"])
            self.dev.set_nonblocking(True)
            self.status.set(f"Connected: {info.get('product_string') or 'Sony DualShock 4'} | USB HID")
        except Exception as e:
            self.dev = None
            self.status.set(f"Could not open DS4 HID device: {e}")

    def choose_hidhide(self):
        global HIDHIDE_CLI
        path = filedialog.askopenfilename(
            title="Select HidHideCLI.exe",
            filetypes=[("HidHideCLI.exe", "HidHideCLI.exe"), ("Programs", "*.exe")])
        if not path:
            return
        path = os.path.normpath(path)
        if os.path.basename(path).lower() != "hidhidecli.exe":
            messagebox.showerror("Wrong file", "Choose HidHideCLI.exe, not HidHideClient.exe.")
            return
        HIDHIDE_CLI = path
        self.hidhide_text.set(path)
        try:
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                f.write(path)
        except OSError as e:
            messagebox.showwarning("Not saved", f"The path works for this session only.\n{e}")

    def refresh(self):
        """Refresh; if the DS4 is missing, unhide it in HidHide and hide it again."""
        if self.running or self.find_device():
            self.connect()
            return
        if not os.path.isfile(HIDHIDE_CLI):
            self.status.set(f"DS4 not found, and HidHideCLI is missing: {HIDHIDE_CLI}")
            return
        try:
            # Let this Python see hidden devices, so hiding again does not block it.
            exes = {sys.executable, getattr(sys, "_base_executable", sys.executable)}
            for exe in exes:
                hidhide("--app-reg", exe)
            # --dev-list prints lines like: --dev-hide "HID\VID_054C&PID_09CC\..."
            sony = [line.split('"')[1] for line in hidhide("--dev-list").splitlines()
                    if line.count('"') >= 2 and "054C" in line.upper()]
            if not sony:
                self.connect()
                self.status.set("DS4 not found, and HidHide is not hiding a Sony device. "
                                "Check the USB cable.")
                return
            self.status.set("Resetting HidHide for the Sony controller...")
            self.root.update_idletasks()
            try:
                for path in sony:
                    hidhide("--dev-unhide", path)
                time.sleep(1.5)
                self.connect()
            finally:
                for path in sony:
                    hidhide("--dev-hide", path)
        except Exception as e:
            self.status.set(f"HidHide reset failed: {e}")

    def start(self):
        if not self.dev:
            self.connect()
        if not self.dev:
            messagebox.showerror("Controller not found", "Connect the PS4 controller by USB first.")
            return
        try:
            self.pad = vg.VX360Gamepad()
            self.running = True
            self.stop_event.clear()
            self.start_btn.config(state="disabled")
            self.stop_btn.config(state="normal")
            threading.Thread(target=self.worker, daemon=True).start()
        except Exception as e:
            messagebox.showerror("Virtual controller error", str(e))

    def worker(self):
        while self.running and not self.stop_event.is_set():
            try:
                data = self.dev.read(64)
                if not data:
                    time.sleep(0.004)
                    continue
                # hidapi may return [report_id, ...] or omit report ID depending on backend.
                if len(data) >= 10 and data[0] == 1:
                    r = data
                elif len(data) >= 9:
                    r = [1] + list(data)
                else:
                    continue

                # DS4 USB report uses bytes 1..9 after report ID.
                dpad = r[5] & 0x0F
                pressed = []
                self.pad.reset()

                for name, (byte_i, bit, xbox) in FACE.items():
                    on = bool(r[byte_i] & (1 << bit))
                    if on:
                        pressed.append(name)
                    if on and not self.disabled[name]:
                        self.pad.press_button(button=xbox)

                for name, (byte_i, bit, xbox) in EXTRA.items():
                    on = bool(r[byte_i] & (1 << bit))
                    if on:
                        pressed.append(name)
                    if name in ("L2", "R2"):
                        continue
                    if on and xbox is not None and not self.disabled[name]:
                        self.pad.press_button(button=xbox)

                if dpad in DPAD_BITS:
                    for btn in DPAD_BITS[dpad]:
                        self.pad.press_button(button=btn)

                lx, ly = stick(r[1]), stick(r[2], True)
                rx, ry = stick(r[3]), stick(r[4], True)
                lt = 0 if self.disabled["L2"] else trigger(r[8])
                rt = 0 if self.disabled["R2"] else trigger(r[9])
                self.pad.left_joystick(x_value=lx, y_value=ly)
                self.pad.right_joystick(x_value=rx, y_value=ry)
                self.pad.left_trigger(value=lt)
                self.pad.right_trigger(value=rt)
                self.pad.update()

                self.state = (frozenset(pressed), dpad, lx, ly, rx, ry, r[8], r[9])
            except Exception as e:
                self.root.after(0, lambda err=str(e): self.stop_with_error(err))
                return

    def stop_with_error(self, err):
        self.stop()
        messagebox.showerror("Input error", f"Filtering stopped safely.\n{err}")

    def stop(self):
        self.running = False
        self.stop_event.set()
        self.state = (frozenset(), 8, 0, 0, 0, 0, 0, 0)
        try:
            if self.pad:
                self.pad.reset()
                self.pad.update()
                self.pad = None
        except Exception:
            pass
        self.start_btn.config(state="normal")
        self.stop_btn.config(state="disabled")
        if self.dev:
            self.status.set("PS4 USB connected | Filtering OFF")

    def close(self):
        self.stop()
        try:
            if self.dev:
                self.dev.close()
        except Exception:
            pass
        self.root.destroy()

if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()