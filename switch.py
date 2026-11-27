# -*- coding: utf-8 -*-
"""WorkBuddy 账号切换器（Windows）。

原理：WorkBuddy 把登录态写在本地一份文件里（加密令牌）。把这份文件按账号各存一份，
切换时替换回去再重启客户端，就不用重新扫码登录了。

本脚本不注入进程、不修改安装包、不占用调试端口，只做三件事：
  1. 备份/替换登录态文件
  2. 改签本地会话的账号归属（可选，让两个号看到同一份「最近」列表）
  3. 重启客户端

用法见 README.md，或运行：python switch.py --help
"""
import argparse
import ctypes
import glob
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
from ctypes import wintypes

HOME = os.path.expanduser("~")
LOCAL = os.environ.get("LOCALAPPDATA", os.path.join(HOME, "AppData", "Local"))

LIVE = os.path.join(LOCAL, "CodeBuddyExtension", "Data", "Public", "auth",
                    "workbuddy-desktop.info")
STORE = os.path.join(HOME, ".workbuddy", "account-switch")
LABELS = os.path.join(STORE, "labels.json")
DB = os.path.join(HOME, ".workbuddy", "workbuddy.db")
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "WorkBuddyAccountPanel"

APP_CANDIDATES = [
    os.path.join(LOCAL, "Programs", "WorkBuddy", "WorkBuddy.exe"),
    r"C:\Program Files\WorkBuddy\WorkBuddy.exe",
    r"C:\Program Files (x86)\WorkBuddy\WorkBuddy.exe",
    r"D:\Program Files\WorkBuddy\WorkBuddy.exe",
    r"D:\Apps\WorkBuddy\WorkBuddy.exe",
]


# ---------------------------------------------------------------- 基础工具
def ensure_store():
    os.makedirs(STORE, exist_ok=True)


def say(msg):
    print(msg, flush=True)
    try:
        ensure_store()
        p = os.path.join(STORE, "switch.log")
        if os.path.exists(p) and os.path.getsize(p) > 200 * 1024:
            os.replace(p, p + ".1")
        with open(p, "a", encoding="utf-8") as f:
            f.write("%s  %s\n" % (time.strftime("%H:%M:%S"), msg))
    except Exception:
        pass


SKELETON = os.path.join(HOME, ".workbuddy", "storage", "skeleton", "account-snapshot.json")


def learn_nickname():
    """客户端把昵称写在 skeleton 里，顺手把它当成账号显示名。"""
    try:
        with open(SKELETON, "r", encoding="utf-8") as f:
            primary = (json.load(f) or {}).get("primary") or {}
        uid, nick = (primary.get("uid") or "").strip(), (primary.get("nickname") or "").strip()
        if not uid or not nick:
            return
        labs = load_labels()
        if labs.get(uid) != nick:
            labs[uid] = nick
            save_labels(labs)
    except Exception:
        pass


def load_labels():
    try:
        with open(LABELS, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_labels(d):
    ensure_store()
    with open(LABELS, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)


def label(uid):
    if not uid:
        return "未登录"
    return load_labels().get(uid) or ("账号 " + uid[:6])


def read_uid(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return ((json.load(f).get("account") or {}).get("uid") or "").strip() or None
    except Exception:
        return None


def snapshots():
    ensure_store()
    out = []
    for p in sorted(glob.glob(os.path.join(STORE, "*.info"))):
        uid = read_uid(p)
        if uid:
            out.append({"path": p, "uid": uid, "label": label(uid),
                        "mtime": os.path.getmtime(p)})
    return out


# ---------------------------------------------------------------- 进程
def _process_entries():
    class PROCESSENTRY32(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", wintypes.LONG),
            ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_char * 260),
        ]

    k = ctypes.windll.kernel32
    snap = k.CreateToolhelp32Snapshot(0x2, 0)
    if snap == -1:
        return []
    out = []
    try:
        e = PROCESSENTRY32()
        e.dwSize = ctypes.sizeof(PROCESSENTRY32)
        ok = k.Process32First(snap, ctypes.byref(e))
        while ok:
            out.append((e.th32ProcessID, e.szExeFile.decode("mbcs", "ignore")))
            ok = k.Process32Next(snap, ctypes.byref(e))
    finally:
        k.CloseHandle(snap)
    return out


def app_pids(exe_name="WorkBuddy.exe"):
    return [pid for pid, name in _process_entries() if name.lower() == exe_name.lower()]


def app_running(exe_name="WorkBuddy.exe"):
    return bool(app_pids(exe_name))


def kill_app(exe_name="WorkBuddy.exe", timeout=8.0):
    pids = app_pids(exe_name)
    if not pids:
        say("客户端没在运行，直接换文件。")
        return True
    say("关闭客户端（%d 个进程）..." % len(pids))
    k = ctypes.windll.kernel32
    for pid in pids:
        h = k.OpenProcess(0x0001, False, pid)      # PROCESS_TERMINATE
        if h:
            k.TerminateProcess(h, 0)
            k.CloseHandle(h)
    t0 = time.time()
    while time.time() - t0 < timeout:
        if not app_pids(exe_name):
            return True
        time.sleep(0.05)

    # TerminateProcess 被拒时（权限/保护进程）换一种机制再试一次
    say("直接结束没成功，改用 taskkill 再试 ...")
    try:
        subprocess.run(["taskkill", "/F", "/T", "/IM", exe_name],
                       capture_output=True, timeout=20,
                       creationflags=0x08000000)
    except Exception as e:
        say("taskkill 失败：%s" % e)
    t0 = time.time()
    while time.time() - t0 < 4:
        if not app_pids(exe_name):
            return True
        time.sleep(0.1)
    return not app_pids(exe_name)


def running_app_path():
    """客户端正在跑的时候，直接从进程里问出它的完整路径，比自己猜准。"""
    k = ctypes.windll.kernel32
    for pid, name in _process_entries():
        if name.lower() != "workbuddy.exe":
            continue
        h = k.OpenProcess(0x1000, False, pid)       # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            continue
        try:
            buf = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(1024)
            if k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                return buf.value
        finally:
            k.CloseHandle(h)
    return None


def find_app():
    env = os.environ.get("WORKBUDDY_EXE")
    if env and os.path.exists(env):
        return env
    p = running_app_path()
    if p and os.path.exists(p):
        return p
    for c in APP_CANDIDATES:
        if os.path.exists(c):
            return c
    # 兜底：从卸载信息里找
    try:
        import winreg
        for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
                try:
                    k = winreg.OpenKey(root, r"Software\Microsoft\Windows\CurrentVersion\Uninstall",
                                       0, winreg.KEY_READ | view)
                except OSError:
                    continue
                for i in range(winreg.QueryInfoKey(k)[0]):
                    try:
                        sub = winreg.EnumKey(k, i)
                        with winreg.OpenKey(k, sub) as sk:
                            name = winreg.QueryValueEx(sk, "DisplayName")[0]
                            if "workbuddy" not in str(name).lower():
                                continue
                            icon = winreg.QueryValueEx(sk, "DisplayIcon")[0]
                            exe = str(icon).split(",")[0].strip('"')
                            if exe.lower().endswith(".exe") and os.path.exists(exe):
                                return exe
                    except OSError:
                        continue
    except Exception:
        pass
    return None


# ---------------------------------------------------------------- 数据库
def _db_conn():
    return sqlite3.connect(DB, timeout=20)


def backup_db():
    ensure_store()
    if not os.path.exists(DB):
        return None
    try:
        con = _db_conn()
        con.execute("pragma wal_checkpoint(TRUNCATE)")
        con.close()
    except Exception as e:
        say("WAL 落盘失败（继续）：%s" % e)
    dst = os.path.join(STORE, "workbuddy.db.bak-" + time.strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(DB, dst)
    return dst


def sync_sessions(target_uid):
    if not os.path.exists(DB):
        return 0
    con = _db_conn()
    try:
        n = con.execute(
            "update sessions set user_id=? "
            "where transport='local' and deleted_at is null and ifnull(user_id,'')<>?",
            (target_uid, target_uid)).rowcount
        con.commit()
        return n
    finally:
        con.close()


def prune(keep_backups=1, keep_maps=3):
    removed = 0
    baks = sorted(glob.glob(os.path.join(STORE, "workbuddy.db.bak-*")))
    for p in (baks[:-keep_backups] if keep_backups else baks):
        try:
            os.remove(p)
            removed += 1
        except OSError:
            pass
    maps = sorted(glob.glob(os.path.join(STORE, "sessions-owner-*.json")))
    for p in (maps[:-keep_maps] if keep_maps else maps):
        try:
            os.remove(p)
            removed += 1
        except OSError:
            pass
    return removed


def dump_owner_map():
    try:
        con = _db_conn()
        rows = con.execute("select id,user_id from sessions "
                           "where transport='local' and deleted_at is null").fetchall()
        con.close()
        path = os.path.join(STORE, "sessions-owner-%s.json" % time.strftime("%Y%m%d-%H%M%S"))
        with open(path, "w", encoding="utf-8") as f:
            json.dump({i: u for i, u in rows}, f, ensure_ascii=False, indent=1)
    except Exception:
        pass


# ---------------------------------------------------------------- 长期记忆
MEM_FILES = ("MEMORY.md", "USER.md")


def _profile_dirs():
    base = os.path.join(HOME, ".workbuddy")
    return sorted(glob.glob(os.path.join(base, "user-*-personal")))


def _backup_memory(path):
    d = os.path.join(STORE, "memory-backup")
    os.makedirs(d, exist_ok=True)
    name = os.path.basename(os.path.dirname(path))[5:13] + "-" + os.path.basename(path)
    dst = os.path.join(d, "%s-%s" % (name, time.strftime("%Y%m%d-%H%M%S")))
    shutil.copy2(path, dst)
    olds = sorted(glob.glob(os.path.join(d, "*")))
    for p in olds[:-6]:
        try:
            os.remove(p)
        except OSError:
            pass


def sync_memory(quiet=False):
    """把最新写入的那份 MEMORY/USER 复制给同一台机器上的其他账号目录。

    只在这台机器上按账号隔离的目录之间同步，不联网、不碰云端记忆。
    """
    dirs = _profile_dirs()
    if len(dirs) < 2:
        return 0
    changed = 0
    for name in MEM_FILES:
        have = [os.path.join(d, name) for d in dirs if os.path.exists(os.path.join(d, name))]
        if len(have) < 2:
            continue
        have.sort(key=os.path.getmtime, reverse=True)
        src = have[0]
        try:
            with open(src, "r", encoding="utf-8") as f:
                src_text = f.read()
        except OSError:
            continue
        for dst in have[1:]:
            try:
                with open(dst, "r", encoding="utf-8") as f:
                    if f.read() == src_text:
                        continue
                _backup_memory(dst)
                shutil.copy2(src, dst)
                changed += 1
                if not quiet:
                    say("记忆已同步：%s（%d 行）" % (name, src_text.count("\n") + 1))
            except OSError as e:
                if not quiet:
                    say("同步 %s 失败：%s" % (name, e))
    return changed


# ---------------------------------------------------------------- 命令
def cmd_list(_):
    cur = read_uid(LIVE) if os.path.exists(LIVE) else None
    say("当前登录：%s" % label(cur))
    snaps = snapshots()
    if not snaps:
        say("还没有保存任何账号。先登录一个账号，再运行：python switch.py save")
        return 0
    for s in snaps:
        mark = "  ← 当前" if s["uid"] == cur else ""
        ts = time.strftime("%Y-%m-%d %H:%M", time.localtime(s["mtime"]))
        say("  %-14s %s  保存于 %s%s" % (s["label"], s["uid"][:8], ts, mark))
    return 0


def cmd_save(args):
    if not os.path.exists(LIVE):
        say("找不到登录态文件：%s" % LIVE)
        say("先启动并登录 WorkBuddy，再运行本命令。")
        return 1
    uid = read_uid(LIVE)
    if not uid:
        say("登录态文件读不出账号 uid（客户端格式可能变了）。")
        return 1
    ensure_store()
    shutil.copy2(LIVE, os.path.join(STORE, uid + ".info"))
    if args.name:
        labs = load_labels()
        labs[uid] = args.name
        save_labels(labs)
    else:
        learn_nickname()
    say("已保存：%s（uid %s…）" % (label(uid), uid[:8]))
    say("现有账号：%s" % "、".join(s["label"] for s in snapshots()))
    return 0


def cmd_rename(args):
    labs = load_labels()
    labs[args.uid] = args.name
    save_labels(labs)
    say("已把 %s… 命名为「%s」" % (args.uid[:8], args.name))
    return 0


def cmd_syncmem(args):
    if getattr(args, "check", False):
        import hashlib
        dirs = _profile_dirs()
        if len(dirs) < 2:
            say("这台机器上只有一个账号目录，没法比较。")
            return 0
        for name in MEM_FILES:
            files = [os.path.join(d, name) for d in dirs
                     if os.path.exists(os.path.join(d, name))]
            if len(files) < 2:
                say("%s：缺少文件，跳过" % name)
                continue
            rows = []
            for p in files:
                b = open(p, "rb").read()
                rows.append((os.path.basename(os.path.dirname(p))[5:13],
                             hashlib.md5(b).hexdigest()[:10], len(b),
                             time.strftime("%H:%M:%S", time.localtime(os.path.getmtime(p)))))
            same = len({r[1] for r in rows}) == 1
            say("%s  %s" % (name, "一致 ✓" if same else "不一致 ✗"))
            for uid, h, n, mt in rows:
                say("    %s  md5=%s  %6d B  %s" % (uid, h, n, mt))
        return 0

    n = sync_memory()
    if not n:
        say("两份记忆已经一致，不用同步。")
    return 0


def cmd_status(args):
    learn_nickname()
    cur = read_uid(LIVE) if os.path.exists(LIVE) else ""
    if args.json:
        print(json.dumps({"current": cur, "label": label(cur),
                          "apps": [{"uid": s["uid"], "label": s["label"]}
                                   for s in snapshots()]}, ensure_ascii=False))
    else:
        return cmd_list(args)
    return 0


def cmd_use(args):
    cur = read_uid(LIVE) if os.path.exists(LIVE) else None
    if not cur:
        say("读不到当前登录态，先确认已经登录过 WorkBuddy。")
        return 1

    snaps = snapshots()
    key = (args.key or "").strip().lower()
    if key:
        hit = [s for s in snaps if s["uid"].lower().startswith(key)
               or s["label"].lower() == key]
    else:
        # 没给名字就是"切到另一个"：两账号时等价于以前的一键切换
        hit = [s for s in snaps if s["uid"] != cur]
    if not hit:
        say("没有可切换的账号。现有：%s" % ("、".join(s["label"] for s in snaps) or "（无）"))
        say("先用官方方式登录另一个账号，再运行：python switch.py save --name 名字")
        return 2
    target = hit[0]
    if target["uid"] == cur:
        say("当前已经是 %s，不用切。" % label(cur))
        return 0

    app = find_app()
    if not app:
        say("找不到 WorkBuddy.exe，请设置环境变量 WORKBUDDY_EXE 指向它。")
        return 3

    t0 = time.time()
    say("切换：%s → %s" % (label(cur), target["label"]))
    if getattr(args, "dry", False):
        say("[演练] 不会关闭客户端、不改任何文件。")
        return 0
    if app_running() and not kill_app():
        say("客户端关不掉，先手动退出（含托盘）再试。")
        return 4

    # 正在用的这份也存一份，免得切过去回不来
    shutil.copy2(LIVE, os.path.join(STORE, cur + ".info"))

    # 客户端已退出，此时同步长期记忆不会被它回写覆盖
    if not getattr(args, "no_memory", False):
        try:
            n = sync_memory(quiet=True)
            if n:
                say("已同步长期记忆：%d 个文件" % n)
        except Exception as e:
            say("记忆同步跳过：%s" % e)

    bak = backup_db()
    dump_owner_map()

    for _ in range(60):
        try:
            shutil.copy2(target["path"], LIVE)
            break
        except PermissionError:
            time.sleep(0.1)
    else:
        say("写登录态失败：文件被占用。")
        return 5

    if read_uid(LIVE) != target["uid"]:
        say("校验失败，回滚。")
        if bak and os.path.exists(bak):
            shutil.copy2(bak, LIVE)
        return 6

    if not args.no_sync:
        try:
            n = sync_sessions(target["uid"])
            say("已同步最近项目：%d 条会话" % n)
        except Exception as e:
            say("最近项目同步失败（不影响登录）：%s" % e)

    subprocess.Popen([app], cwd=os.path.dirname(app), close_fds=True)
    prune(keep_backups=1, keep_maps=3)
    say("完成，用时 %.1f 秒（客户端启动另需几秒）" % (time.time() - t0))
    return 0


def cmd_clean(args):
    n = prune(keep_backups=0 if args.all else 1, keep_maps=3)
    say("已清理 %d 个文件。" % n)
    return 0


def _pythonw_path():
    pyw = sys.executable or ""
    if pyw.lower().endswith("python.exe"):
        cand = pyw[:-len("python.exe")] + "pythonw.exe"
        if os.path.exists(cand):
            return cand
    return pyw


def _startup_dir():
    appdata = os.environ.get("APPDATA") or os.path.join(HOME, "AppData", "Roaming")
    return os.path.join(appdata, "Microsoft", "Windows", "Start Menu", "Programs", "Startup")


def _vbs_path():
    # 文件名保持纯 ASCII：中文文件名在这台机器上写入启动文件夹会被拒
    return os.path.join(_startup_dir(), "WorkBuddyPanel.vbs")


def _write_vbs(panel):
    os.makedirs(_startup_dir(), exist_ok=True)
    body = ('Set s = CreateObject("WScript.Shell")\r\n'
            's.Run """%s"" ""%s""", 0, False\r\n' % (_pythonw_path(), panel))
    # 纯 ASCII 无 BOM：带 BOM 的 VBS 在某些系统上会报“无效字符”
    with open(_vbs_path(), "w", encoding="ascii", newline="") as f:
        f.write(body)


def cmd_startup(args):
    """开机自启用「启动文件夹 + VBS」而不是注册表 Run：
    VBS 能让 pythonw 完全不闪黑框，启动文件夹由资源管理器拉起，比 Run 键稳。"""
    panel = os.path.join(os.path.dirname(os.path.abspath(__file__)), "panel.py")
    try:
        if args.on:
            _write_vbs(panel)
            say("已设置开机自启（启动文件夹）。")
        else:
            p = _vbs_path()
            if os.path.exists(p):
                os.remove(p)
            say("已取消开机自启。")

        # 顺手清掉旧版本写在注册表 Run 里的项，避免两个都启动
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, RUN_NAME)
                say("已清理旧的注册表自启项。")
        except FileNotFoundError:
            pass
        except OSError:
            pass
        return 0
    except Exception as e:
        say("修改开机自启失败：%s" % e)
        return 1


def main():
    ap = argparse.ArgumentParser(
        prog="switch.py",
        description="WorkBuddy 账号切换器：保存登录态快照，一键切换，不用重新扫码。")
    sub = ap.add_subparsers(dest="cmd")

    sub.add_parser("list", help="列出已保存的账号").set_defaults(func=cmd_list)

    p = sub.add_parser("save", help="把当前登录的账号存成快照")
    p.add_argument("--name", help="给这个账号起个名字，例如 个人号")
    p.set_defaults(func=cmd_save)

    p = sub.add_parser("use", help="切换到某个账号（填名字或 uid 前几位）")
    p.add_argument("key", nargs="?", help="账号名或 uid 前几位；不填则切到另一个账号")
    p.add_argument("--no-sync", action="store_true", help="不改签会话，保持两个号各自的历史")
    p.add_argument("--no-memory", action="store_true", help="不同步长期记忆（MEMORY.md / USER.md）")
    p.add_argument("--dry", action="store_true", help="只演练，不关客户端不改文件")
    p.set_defaults(func=cmd_use)

    p = sub.add_parser("toggle", help="切到另一个账号（use 的简写，兼容旧入口）")
    p.add_argument("--no-sync", action="store_true")
    p.add_argument("--no-memory", action="store_true")
    p.add_argument("--dry", action="store_true")
    p.set_defaults(func=cmd_use, key=None)

    p = sub.add_parser("syncmem", help="只同步长期记忆，不切号")
    p.add_argument("--check", action="store_true", help="只比对，不写入")
    p.set_defaults(func=cmd_syncmem)

    p = sub.add_parser("status", help="输出当前账号（--json 供程序调用）")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("rename", help="给已保存的账号改名")
    p.add_argument("uid")
    p.add_argument("name")
    p.set_defaults(func=cmd_rename)

    p = sub.add_parser("clean", help="清理数据库备份")
    p.add_argument("--all", action="store_true", help="全部删除（默认保留最近一份）")
    p.set_defaults(func=cmd_clean)

    p = sub.add_parser("startup", help="开机自启开关")
    p.add_argument("on", choices=["on", "off"])
    p.set_defaults(func=cmd_startup)

    args = ap.parse_args()
    if not getattr(args, "func", None):
        ap.print_help()
        return 0
    if args.cmd == "startup":
        args.on = args.on == "on"
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
