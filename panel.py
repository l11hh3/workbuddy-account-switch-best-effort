# -*- coding: utf-8 -*-
"""WorkBuddy 账号切换小面板。

一个独立的小窗口，列出已保存的账号，点一下就切过去。
它不注入客户端、不修改安装包、不占用调试端口——只是调用 switch.py。

启动：pythonw panel.py      （无控制台窗口）
自启：python switch.py startup on
"""
import ctypes
import json
import os
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SWITCH = os.path.join(HERE, "switch.py")
LOG_DIR = os.path.join(os.path.expanduser("~"), ".workbuddy", "account-switch")

# 最早的一行日志：证明脚本被执行过（哪怕后面 tkinter 起不来）
try:
    os.makedirs(LOG_DIR, exist_ok=True)
    with open(os.path.join(LOG_DIR, "panel.log"), "a", encoding="utf-8") as _f:
        _f.write("%s  boot  pid=%s  cwd=%s\n" % (
            time.strftime("%m-%d %H:%M:%S"), os.getpid(), os.getcwd()))
except Exception:
    pass

import tkinter as tk
CREATE_NO_WINDOW = 0x08000000

INK = "#111827"
MUTED = "#6b7280"
LINE = "#e5e7eb"
BLUE = "#2563eb"
BLUE_HOVER = "#1d4ed8"
BLUE_DOWN = "#1e40af"
BG = "#ffffff"


def enable_dpi_awareness():
    """不声明 DPI 感知的话，Windows 会把窗口位图拉伸，字就发虚。"""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def system_dpi():
    try:
        return int(ctypes.windll.user32.GetDpiForSystem())
    except Exception:
        return 96


def log(text):
    try:
        p = os.path.join(LOG_DIR, "panel.log")
        os.makedirs(LOG_DIR, exist_ok=True)
        if os.path.exists(p) and os.path.getsize(p) > 200 * 1024:
            os.replace(p, p + ".1")
        import time as _t
        with open(p, "a", encoding="utf-8") as f:
            f.write("%s  %s\n" % (_t.strftime("%m-%d %H:%M:%S"), text))
    except Exception:
        pass


def run_switch(args):
    """优先在本进程里直接调 switch，避免 pythonw 起子进程这条路的各种坑；
    真出问题再回退到独立进程。"""
    try:
        import contextlib
        import importlib
        import io

        sys.path.insert(0, HERE)
        sw = importlib.import_module("switch")
        importlib.reload(sw)          # 始终用磁盘上的最新代码

        argv_backup = sys.argv[:]
        buf = io.StringIO()
        rc = 0
        try:
            sys.argv = ["switch.py"] + list(args)
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                sw.main()
        except SystemExit as e:
            rc = int(e.code or 0)
        finally:
            sys.argv = argv_backup
        return buf.getvalue().strip(), rc
    except Exception as e:
        log("进程内调用失败，回退子进程：%s" % e)

    kw = {}
    if os.name == "nt":
        kw["creationflags"] = CREATE_NO_WINDOW
    p = subprocess.run([sys.executable, SWITCH] + args,
                       capture_output=True, text=True, timeout=300, **kw)
    out = (p.stdout or "").strip()
    if p.stderr.strip():
        out += "\n" + p.stderr.strip()
    return out, p.returncode


def get_status():
    try:
        out, _rc = run_switch(["status", "--json"])
        line = [l for l in out.splitlines() if l.strip().startswith("{")][-1]
        return json.loads(line)
    except Exception as e:
        log("status 失败：%s" % e)
        return {"current": "", "label": "未登录", "apps": []}


class Panel(tk.Tk):
    def __init__(self):
        super().__init__()
        self.scale = max(1.0, system_dpi() / 96.0)
        self.tk.call("tk", "scaling", system_dpi() / 72.0)

        self.title("账号切换")
        self.resizable(False, False)
        self.configure(bg=BG)
        try:
            self.attributes("-topmost", True)
        except Exception:
            pass

        s = self.scale
        card = tk.Frame(self, bg=BG, highlightbackground=LINE, highlightthickness=1)
        card.pack(fill="both", expand=True)
        wrap = tk.Frame(card, bg=BG, padx=int(16 * s), pady=int(14 * s))
        wrap.pack(fill="both", expand=True)

        tk.Label(wrap, text="当前账号", font=("Microsoft YaHei UI", 9),
                 bg=BG, fg=MUTED, anchor="w").pack(fill="x")

        row = tk.Frame(wrap, bg=BG)
        row.pack(fill="x", pady=(int(2 * s), int(12 * s)))
        dot = tk.Canvas(row, width=int(10 * s), height=int(10 * s), bg=BG,
                        highlightthickness=0)
        dot.pack(side="left", padx=(0, int(7 * s)), pady=(int(6 * s), 0))
        dot.create_oval(0, 0, int(10 * s), int(10 * s), fill="#22c55e", outline="")
        self.lbl_cur = tk.Label(row, text="", font=("Microsoft YaHei UI", 13, "bold"),
                                bg=BG, fg=INK, anchor="w")
        self.lbl_cur.pack(side="left", fill="x")

        self.btns = tk.Frame(wrap, bg=BG)
        self.btns.pack(fill="x")

        self.hint = tk.Label(wrap, text="", font=("Microsoft YaHei UI", 9),
                             bg=BG, fg=MUTED, anchor="w", justify="left",
                             wraplength=int(232 * s))
        self.hint.pack(fill="x", pady=(int(10 * s), int(6 * s)))

        tk.Frame(wrap, bg=LINE, height=1).pack(fill="x", pady=(int(4 * s), int(10 * s)))

        bottom = tk.Frame(wrap, bg=BG)
        bottom.pack(fill="x")
        tk.Label(bottom, text="点一下切换，随时可关", font=("Microsoft YaHei UI", 9),
                 bg=BG, fg=MUTED).pack(side="left")

        logs = tk.Label(bottom, text="日志", font=("Microsoft YaHei UI", 9),
                        bg=BG, fg=MUTED, cursor="hand2")
        logs.pack(side="right", padx=(0, int(10 * s)))
        logs.bind("<Button-1>", lambda e: self.open_log())
        logs.bind("<Enter>", lambda e: logs.config(fg=INK))
        logs.bind("<Leave>", lambda e: logs.config(fg=MUTED))

        close = tk.Label(bottom, text="关闭", font=("Microsoft YaHei UI", 9),
                         bg=BG, fg=MUTED, cursor="hand2")
        close.pack(side="right")
        close.bind("<Button-1>", lambda e: self.destroy())
        close.bind("<Enter>", lambda e: close.config(fg=INK))
        close.bind("<Leave>", lambda e: close.config(fg=MUTED))

        self.refresh()

        log("启动 v3  pid=%s  py=%s  当前=%s" % (
            os.getpid(), os.path.basename(sys.executable), self.lbl_cur.cget("text")))

    def say(self, text, error=False):
        self.hint.config(text=text, fg="#b91c1c" if error else MUTED)

    def open_log(self):
        p = os.path.join(LOG_DIR, "switch.log")
        if not os.path.exists(p):
            p2 = os.path.join(LOG_DIR, "panel.log")
            p = p2 if os.path.exists(p2) else p
        try:
            if os.path.exists(p):
                os.startfile(p)
            else:
                self.say("还没有日志（说明切号没真正执行到脚本）。", error=True)
        except Exception as e:
            self.say("打不开日志：%s" % e, error=True)

    def make_button(self, text, command):
        s = self.scale
        b = tk.Label(self.btns, text=text, font=("Microsoft YaHei UI", 10, "bold"),
                     bg=BLUE, fg="#ffffff", cursor="hand2",
                     padx=int(10 * s), pady=int(8 * s))
        b.pack(fill="x", pady=(0, int(6 * s)))
        b.bind("<Button-1>", lambda e: command())
        b.bind("<Enter>", lambda e: b.config(bg=BLUE_HOVER))
        b.bind("<Leave>", lambda e: b.config(bg=BLUE))
        b.bind("<ButtonPress-1>", lambda e: b.config(bg=BLUE_DOWN))
        b.bind("<ButtonRelease-1>", lambda e: b.config(bg=BLUE_HOVER))
        return b

    def refresh(self):
        st = get_status()
        cur = st.get("current") or ""
        self.lbl_cur.config(text=st.get("label") or "未登录")

        for w in self.btns.winfo_children():
            w.destroy()

        others = [a for a in st.get("apps", []) if a.get("uid") != cur]
        if not others:
            self.say("还没有第二个账号。\n登录另一个账号后运行：python switch.py save")
            return

        for acct in others[:4]:
            self.make_button("切到 %s" % acct["label"],
                             lambda a=acct: self.do_switch(a))
        self.say("换号 1 秒内完成；客户端重启另需几秒。")

    def do_switch(self, acct):
        for w in self.btns.winfo_children():
            w.unbind("<Button-1>")
            w.config(bg="#93b4f5", cursor="arrow", text="正在切到 %s ..." % acct["label"])
        self.say("正在关闭客户端、替换登录态 ...")

        def work():
            try:
                out, rc = run_switch(["use", acct["label"]])
            except Exception as e:
                out, rc = "调用 switch.py 失败：%s" % e, -1
            log("use %s rc=%s\n%s" % (acct["label"], rc, out))
            self.after(0, lambda: self.done(out, rc))

        threading.Thread(target=work, daemon=True).start()

    def done(self, out, rc=0):
        tail = [l for l in out.splitlines() if l.strip()]
        msg = "\n".join(tail[-3:]) if tail else "完成"
        self.hint.config(fg="#b91c1c" if rc else MUTED)
        self.say(msg)
        self.after(600, self.refresh)


def main():
    enable_dpi_awareness()
    app = Panel()
    app.mainloop()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception:
        import traceback
        log("崩溃：\n" + traceback.format_exc())
        raise
