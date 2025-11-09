# scheduler_suggestion_integration.py
# Contains SchedulerManager, SuggestionDialog, RecycleBinManager and helpers.
# (Full code adapted from earlier message; self-contained.)

import os
import shutil
import time
import threading
import hashlib
import json
from datetime import datetime
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

APP_RECYCLE_DIR = os.path.join(os.path.expanduser("~"), ".filesphere_recycle")
CONFIG_FILE = os.path.join(os.path.expanduser("~"), ".filesphere_config.json")
DEFAULT_AGE_DAYS = 180
DEFAULT_SIZE_BYTES = 100 * 1024 * 1024
MAX_SUGGESTIONS = 200
HASH_SAMPLE_BYTES = 8192

os.makedirs(APP_RECYCLE_DIR, exist_ok=True)


def human_size(n):
    try:
        n = float(n)
    except Exception:
        return str(n)
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if n < 1024.0:
            if unit == "B":
                return f"{int(n)} {unit}"
            return f"{n:0.1f} {unit}"
        n /= 1024.0
    return f"{n:0.1f} PB"


def load_config():
    if not os.path.exists(CONFIG_FILE):
        cfg = {"ignore_patterns": [], "whitelist_paths": []}
        try:
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(cfg, f, indent=2)
        except Exception:
            pass
        return cfg
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"ignore_patterns": [], "whitelist_paths": []}


def save_config(cfg):
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
    except Exception:
        pass


def is_protected_path(p):
    p = os.path.abspath(p).lower()
    protected = []
    if os.name == "nt":
        protected += [os.environ.get("WINDIR", "C:\\Windows").lower(),
                      os.path.join(os.environ.get("PROGRAMFILES", "C:\\Program Files")).lower(),
                      os.path.join(os.environ.get("PROGRAMFILES(X86)", "C:\\Program Files (x86)")).lower()]
    else:
        protected += ["/bin", "/sbin", "/usr", "/etc", "/var", "/boot", "/proc", "/dev", "/sys"]
    return any(p.startswith(x) for x in protected if x)


def sample_hash(path):
    try:
        size = os.path.getsize(path)
    except Exception:
        return None
    try:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            if size <= HASH_SAMPLE_BYTES * 2:
                h.update(f.read())
            else:
                h.update(f.read(HASH_SAMPLE_BYTES))
                f.seek(max(0, size - HASH_SAMPLE_BYTES))
                h.update(f.read(HASH_SAMPLE_BYTES))
        return h.hexdigest()
    except Exception:
        return None


class RecycleBinManager:
    def __init__(self, recycle_dir=APP_RECYCLE_DIR):
        self.repath = recycle_dir
        os.makedirs(self.repath, exist_ok=True)
        self.meta_file = os.path.join(self.repath, "meta.json")
        self._load_meta()

    def _load_meta(self):
        if os.path.exists(self.meta_file):
            try:
                with open(self.meta_file, "r", encoding="utf-8") as f:
                    self.meta = json.load(f)
            except Exception:
                self.meta = {}
        else:
            self.meta = {}

    def _save_meta(self):
        try:
            with open(self.meta_file, "w", encoding="utf-8") as f:
                json.dump(self.meta, f, indent=2)
        except Exception:
            pass

    def move_to_recycle(self, path):
        path = os.path.abspath(path)
        if not os.path.exists(path):
            return False, "Path does not exist"
        base = os.path.basename(path)
        ts = int(time.time() * 1000)
        name = f"{ts}_{base}"
        dest = os.path.join(self.repath, name)
        try:
            shutil.move(path, dest)
            self.meta[name] = {"original": path, "time": ts}
            self._save_meta()
            return name
        except Exception as e:
            return False, str(e)

    def list_recycle(self):
        items = []
        for k, v in self.meta.items():
            p = os.path.join(self.repath, k)
            items.append({"id": k, "recycled_path": p, "original": v.get("original"), "time": v.get("time")})
        items.sort(key=lambda x: x["time"] or 0, reverse=True)
        return items

    def restore(self, recycle_id):
        meta = self.meta.get(recycle_id)
        if not meta:
            return False, "Not found"
        src = os.path.join(self.repath, recycle_id)
        dst = meta.get("original")
        try:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.move(src, dst)
            del self.meta[recycle_id]
            self._save_meta()
            return True, None
        except Exception as e:
            return False, str(e)

    def purge(self, recycle_id):
        meta = self.meta.get(recycle_id)
        if not meta:
            return False, "Not found"
        src = os.path.join(self.repath, recycle_id)
        try:
            if os.path.isdir(src):
                shutil.rmtree(src)
            else:
                os.remove(src)
        except Exception:
            pass
        try:
            del self.meta[recycle_id]
            self._save_meta()
        except Exception:
            pass
        return True, None


class SuggestionScanner:
    def __init__(self, cfg=None):
        self.cfg = cfg or load_config()

    def _matches_ignore(self, path):
        lp = path.lower()
        for pat in self.cfg.get("ignore_patterns", []):
            if pat and pat.lower() in lp:
                return True
        for w in self.cfg.get("whitelist_paths", []):
            if w and os.path.abspath(path).startswith(os.path.abspath(w)):
                return True
        return False

    def _gather_candidates(self, target_path, age_days=DEFAULT_AGE_DAYS, size_bytes=DEFAULT_SIZE_BYTES, include_duplicates=True):
        candidates = []
        if not os.path.exists(target_path):
            return candidates
        now_ts = time.time()
        hashmap = {}

        def check_file(p):
            try:
                if self._matches_ignore(p):
                    return
                if is_protected_path(p):
                    return
                st = os.stat(p)
                if not os.path.isfile(p):
                    return
                size = st.st_size
                mtime = st.st_mtime
                age_days_actual = (now_ts - mtime) / (3600 * 24)
                score = 0
                reasons = []
                if size >= size_bytes:
                    score += 40
                    reasons.append(f"Large ({human_size(size)})")
                if age_days_actual >= age_days:
                    score += 40
                    reasons.append(f"Old ({int(age_days_actual)} days)")
                ext = os.path.splitext(p)[1].lower()
                if ext in [".tmp", ".part", ".crdownload", ".log", ".cache", ".bak", ".old", ".msi", ".exe"]:
                    score += 20
                    reasons.append("Temporary/installer")
                if size < 1024:
                    score -= 10
                if include_duplicates:
                    h = sample_hash(p)
                    if h:
                        hashmap.setdefault(h, []).append(p)
                if score > 0 or size >= size_bytes or age_days_actual >= age_days:
                    candidates.append({
                        "path": p,
                        "size": size,
                        "mtime": mtime,
                        "ctime": st.st_ctime,
                        "score": score,
                        "reasons": reasons
                    })
            except Exception:
                pass

        if os.path.isfile(target_path):
            check_file(target_path)
        else:
            for root, dirs, files in os.walk(target_path):
                # prune .git, node_modules for speed (common)
                if '.git' in dirs:
                    dirs.remove('.git')
                for f in files:
                    check_file(os.path.join(root, f))
        if hashmap:
            for h, paths in hashmap.items():
                if len(paths) > 1:
                    for p in paths:
                        for c in candidates:
                            if c["path"] == p:
                                c["score"] += 30
                                c["reasons"].append("Duplicate")
        candidates.sort(key=lambda x: x.get("score", 0), reverse=True)
        return candidates

    def scan(self, target_path, age_days=DEFAULT_AGE_DAYS, size_bytes=DEFAULT_SIZE_BYTES, max_items=MAX_SUGGESTIONS):
        res = self._gather_candidates(target_path, age_days, size_bytes, include_duplicates=True)
        return res[:max_items]


class SuggestionDialog(tk.Toplevel):
    def __init__(self, parent, candidates, recycle_manager=None, config=None, on_applied=None):
        super().__init__(parent)
        self.parent = parent
        self.title("Cleanup Suggestions")
        self.geometry("950x540")
        self.transient(parent)
        try:
            self.grab_set()
        except Exception:
            pass
        self.candidates = candidates
        self.rc = recycle_manager or RecycleBinManager()
        self.cfg = config or load_config()
        self.on_applied = on_applied
        self._build_ui()
        self._populate_table()

    def _build_ui(self):
        top = tk.Frame(self)
        top.pack(fill="x", padx=8, pady=8)
        tk.Label(top, text=f"Suggestions found: {len(self.candidates)}", font=("Segoe UI", 12, "bold")).pack(side="left")
        btn_frame = tk.Frame(top)
        btn_frame.pack(side="right")
        tk.Button(btn_frame, text="Discard Selected → Recycle Bin", command=self.discard_selected).pack(side="left", padx=4)
        tk.Button(btn_frame, text="Keep Selected", command=self.keep_selected).pack(side="left", padx=4)
        tk.Button(btn_frame, text="Snooze 60m", command=lambda: self._snooze(60)).pack(side="left", padx=4)
        tk.Button(btn_frame, text="Close", command=self.close).pack(side="left", padx=4)

        main = tk.Frame(self)
        main.pack(fill="both", expand=True, padx=8, pady=6)

        left = tk.Frame(main)
        left.pack(side="left", fill="both", expand=True)

        cols = ("#", "Name", "Size", "Age", "Score", "Reason")
        self.tree = ttk.Treeview(left, columns=cols, show="headings", selectmode="extended", height=18)
        for c in cols:
            self.tree.heading(c, text=c)
            if c == "#":
                self.tree.column(c, width=40, anchor="center")
            elif c == "Name":
                self.tree.column(c, width=360, anchor="w")
            elif c == "Size":
                self.tree.column(c, width=90, anchor="e")
            elif c == "Age":
                self.tree.column(c, width=80, anchor="center")
            elif c == "Score":
                self.tree.column(c, width=70, anchor="center")
            else:
                self.tree.column(c, width=180, anchor="w")
        self.tree.pack(fill="both", expand=True, side="top")
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        action_row = tk.Frame(left)
        action_row.pack(fill="x", pady=6)
        tk.Button(action_row, text="Open", command=self.open_selected).pack(side="left", padx=6)
        tk.Button(action_row, text="Ignore Forever", command=self.ignore_selected_forever).pack(side="left", padx=6)
        tk.Button(action_row, text="Show Location", command=self.show_location).pack(side="left", padx=6)

        right = tk.Frame(main, width=320)
        right.pack(side="right", fill="y", padx=(8, 0))
        tk.Label(right, text="Preview / Details", font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(2, 6))
        self.preview_txt = tk.Text(right, width=40, height=25, wrap="word")
        self.preview_txt.pack(fill="both", expand=True)

    def _fmt_age(self, mtime):
        try:
            days = int((time.time() - mtime) / (3600 * 24))
            if days < 1:
                return "Today"
            if days < 30:
                return f"{days} d"
            if days < 365:
                months = days // 30
                return f"{months} mo"
            return f"{days // 365} y"
        except Exception:
            return "?"

    def _populate_table(self):
        self.tree.delete(*self.tree.get_children())
        for i, c in enumerate(self.candidates, start=1):
            name = os.path.basename(c["path"])
            size = human_size(c.get("size", 0))
            age = self._fmt_age(c.get("mtime", 0))
            score = c.get("score", 0)
            reason = ", ".join(c.get("reasons", []))
            self.tree.insert("", "end", iid=str(i - 1), values=(i, name, size, age, score, reason))

    def _on_select(self, event=None):
        sel = self.tree.selection()
        if not sel:
            self.preview_txt.delete("1.0", tk.END)
            return
        idx = int(sel[0])
        cand = self.candidates[idx]
        self.preview_txt.delete("1.0", tk.END)
        info_lines = [
            f"Name: {os.path.basename(cand['path'])}",
            f"Path: {cand['path']}",
            f"Size: {human_size(cand.get('size', 0))}",
            f"Modified: {datetime.fromtimestamp(cand.get('mtime', 0)).isoformat(sep=' ', timespec='seconds')}",
            f"Score: {cand.get('score', 0)}",
            "Reasons: " + ", ".join(cand.get("reasons", [])),
            "",
            "Preview:",
            "--------",
        ]
        self.preview_txt.insert("1.0", "\n".join(info_lines))
        try:
            p = cand["path"]
            ext = os.path.splitext(p)[1].lower()
            if ext in [".txt", ".py", ".md", ".csv", ".log", ".json", ".xml"]:
                with open(p, "r", encoding="utf-8", errors="ignore") as f:
                    text = f.read(4096)
                self.preview_txt.insert(tk.END, "\n" + text)
        except Exception:
            pass

    def _get_selected_candidates(self):
        sel = self.tree.selection()
        return [(int(i), self.candidates[int(i)]) for i in sel]

    def open_selected(self):
        sel = self._get_selected_candidates()
        if not sel:
            messagebox.showinfo("Open", "Select items first.")
            return
        for idx, c in sel:
            path = c["path"]
            try:
                if os.path.exists(path):
                    if os.name == "nt":
                        os.startfile(path)
                    else:
                        import subprocess
                        subprocess.run(["xdg-open", path], check=False)
                else:
                    messagebox.showwarning("Open", f"Path missing: {path}")
            except Exception as e:
                messagebox.showwarning("Open", f"Cannot open: {e}")

    def show_location(self):
        sel = self._get_selected_candidates()
        if not sel:
            messagebox.showinfo("Location", "Select an item.")
            return
        idx, c = sel[0]
        path = c["path"]
        folder = os.path.dirname(path)
        try:
            if os.name == "nt":
                subprocess = __import__("subprocess")
                subprocess.run(["explorer", "/select,", path], check=False)
            else:
                import subprocess
                subprocess.run(["xdg-open", folder], check=False)
        except Exception:
            messagebox.showinfo("Location", f"Folder: {folder}")

    def ignore_selected_forever(self):
        sel = self._get_selected_candidates()
        if not sel:
            messagebox.showinfo("Ignore", "Select items to ignore.")
            return
        cfg = self.cfg
        for idx, c in sel:
            p = c["path"]
            pat = os.path.basename(p)
            if pat not in cfg.get("ignore_patterns", []):
                cfg.setdefault("ignore_patterns", []).append(pat)
        save_config(cfg)
        messagebox.showinfo("Ignore", "Selected patterns will be ignored in future suggestions.")
        self.close()

    def keep_selected(self):
        sel = self._get_selected_candidates()
        if not sel:
            messagebox.showinfo("Keep", "Select items to keep.")
            return
        ids = {int(i) for i, _ in sel}
        self.candidates = [c for idx, c in enumerate(self.candidates) if idx not in ids]
        self._populate_table()
        self.preview_txt.delete("1.0", tk.END)
        messagebox.showinfo("Keep", f"Marked {len(ids)} items as kept (won't be moved).")

    def discard_selected(self):
        sel = self._get_selected_candidates()
        if not sel:
            messagebox.showinfo("Discard", "Select items to discard (move to Recycle Bin).")
            return
        if not messagebox.askyesno("Confirm", f"Move {len(sel)} selected file(s) to Recycle Bin?"):
            return
        failed = []
        moved = []
        for idx, c in sel:
            p = c["path"]
            if not os.path.exists(p):
                failed.append((p, "Not found"))
                continue
            res = self.rc.move_to_recycle(p)
            if not res:
                failed.append((p, str(res)))
            else:
                moved.append((p, res))
        if failed:
            messagebox.showwarning("Partial", f"Moved {len(moved)} files. Failures: {len(failed)} (see details).")
            details = "\n".join(f"{p} — {e}" for p, e in failed[:10])
            top = tk.Toplevel(self)
            top.title("Failures")
            txt = tk.Text(top, height=12, width=100)
            txt.pack(fill="both", expand=True)
            txt.insert("1.0", details)
        else:
            messagebox.showinfo("Done", f"Moved {len(moved)} files to Recycle Bin.")
        moved_paths = {p for p, _ in moved}
        self.candidates = [c for c in self.candidates if c["path"] not in moved_paths]
        self._populate_table()
        if callable(self.on_applied):
            try:
                self.on_applied({"moved": moved, "failed": failed})
            except Exception:
                pass

    def _snooze(self, mins):
        messagebox.showinfo("Snooze", f"Suggestions snoozed for {mins} minutes.")
        self.close()

    def close(self):
        try:
            self.grab_release()
        except Exception:
            pass
        self.destroy()


class SchedulerManager:
    def __init__(self, root, config=None):
        self.root = root
        self.config = config or load_config()
        self.scanner = SuggestionScanner(self.config)
        self.recycle = RecycleBinManager()
        self.tasks = {}
        self._lock = threading.Lock()
        self._task_counter = 0
        self._running = True

    def start(self):
        self._running = True

    def stop(self):
        self._running = False

    def add_task(self, name, kind, interval_min, target_path, age_days=DEFAULT_AGE_DAYS, size_bytes=DEFAULT_SIZE_BYTES):
        with self._lock:
            tid = str(int(time.time() * 1000))
            task = {
                "id": tid,
                "name": name,
                "kind": kind,
                "interval_min": int(interval_min),
                "target": target_path,
                "next_run": time.time() + int(interval_min) * 60,
                "age_days": age_days,
                "size_bytes": size_bytes,
                "active": True
            }
            self.tasks[tid] = task
            t = threading.Thread(target=self._task_loop, args=(tid,), daemon=True)
            t.start()
            return tid

    def remove_task(self, task_id):
        with self._lock:
            if task_id in self.tasks:
                self.tasks[task_id]["active"] = False
                del self.tasks[task_id]
                return True
            return False

    def _task_loop(self, task_id):
        while self._running:
            with self._lock:
                task = self.tasks.get(task_id)
                if not task or not task.get("active"):
                    return
                now = time.time()
                delay = max(0, task["next_run"] - now)
            slept = 0.0
            while slept < delay and self._running:
                time.sleep(min(1.0, delay - slept))
                slept += 1.0
            if not self._running:
                return
            with self._lock:
                task = self.tasks.get(task_id)
                if not task or not task.get("active"):
                    return
                task["next_run"] = time.time() + task["interval_min"] * 60
            try:
                if task["kind"] == "suggest":
                    print(f"[Scheduler] Running task id={task.get('id')} name={task.get('name')} target={task.get('target')}")
                    self._run_suggestion_task(task)
            except Exception:
                pass

    def _run_suggestion_task(self, task):
        target = task["target"]
        if not os.path.exists(target):
            return
        candidates = self.scanner.scan(target, age_days=task.get("age_days", DEFAULT_AGE_DAYS),
                                       size_bytes=task.get("size_bytes", DEFAULT_SIZE_BYTES),
                                       max_items=MAX_SUGGESTIONS)
        if not candidates:
            print("[Scheduler] No suggestions found.")
            return

        def show_dialog():
            dlg = SuggestionDialog(self.root, candidates, recycle_manager=self.recycle, config=self.config,
                                   on_applied=lambda result: None)
            dlg.wait_window()
        try:
            self.root.after(10, show_dialog)
        except Exception:
            pass

    def list_tasks(self):
        with self._lock:
            return list(self.tasks.values())


def map_ui_kind_to_internal(kind_str):
    if not kind_str:
        return "suggest"
    k = kind_str.strip().lower()
    if k in ("cleanup", "auto-cleanup", "autosuggest", "suggestcleanup"):
        return "suggest"
    if k in ("suggest", "suggestion"):
        return "suggest"
    return k


def run_suggestion_now_from_ui(scheduler_manager, task_name, target_path, age_days=DEFAULT_AGE_DAYS, size_bytes=DEFAULT_SIZE_BYTES):
    if not isinstance(scheduler_manager, SchedulerManager):
        raise ValueError("scheduler_manager must be SchedulerManager instance")
    if not os.path.exists(target_path):
        messagebox.showerror("Run Suggestion", "Target path does not exist")
        return
    candidates = scheduler_manager.scanner.scan(target_path, age_days=age_days, size_bytes=size_bytes, max_items=MAX_SUGGESTIONS)
    if not candidates:
        messagebox.showinfo("Run Suggestion", "No suggestions found.")
        return

    def show():
        dlg = SuggestionDialog(scheduler_manager.root, candidates, recycle_manager=scheduler_manager.recycle, config=scheduler_manager.config)
        dlg.wait_window()
    try:
        scheduler_manager.root.after(10, show)
    except Exception:
        pass
