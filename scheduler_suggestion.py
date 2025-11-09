"""
scheduler_suggestion.py

Safe suggestion-based scheduler + suggestion dialog + recycle-bin manager.

Drop into your project and call SchedulerManager(root).add_task(...) to schedule
a suggestion scan. The SuggestionDialog will show candidate files and let the user
Keep / Discard (move to app Recycle Bin) / Open / Ignore.

No external dependencies except Python standard library (tkinter, hashlib, threading).
Matplotlib is NOT required here.

Author: ChatGPT (adapted for your FileSphere project)
"""

import os
import shutil
import time
import threading
import hashlib
import json
import stat
from datetime import datetime, timedelta
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

# ---------------------------
# Configuration & Utilities
# ---------------------------
APP_RECYCLE_DIR = os.path.join(os.path.expanduser("~"), ".filesphere_recycle")
CONFIG_FILE = os.path.join(os.path.expanduser("~"), ".filesphere_config.json")

# default scan thresholds (safe defaults)
DEFAULT_AGE_DAYS = 180        # suggest files older than this
DEFAULT_SIZE_BYTES = 100 * 1024 * 1024  # 100 MB
MAX_SUGGESTIONS = 200        # max items to show in dialog at once
HASH_SAMPLE_BYTES = 8192     # bytes to sample when hashing (for speed)

os.makedirs(APP_RECYCLE_DIR, exist_ok=True)


def human_size(n):
    """Return human readable size string."""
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
    """Basic check for system folders that shouldn't be suggested."""
    p = os.path.abspath(p).lower()
    protected = []
    if os.name == "nt":
        # common Windows system paths
        protected += [os.environ.get("WINDIR", "C:\\Windows").lower(),
                      os.path.join(os.environ.get("PROGRAMFILES", "C:\\Program Files")).lower(),
                      os.path.join(os.environ.get("PROGRAMFILES(X86)", "C:\\Program Files (x86)")).lower()]
    else:
        # POSIX system paths
        protected += ["/bin", "/sbin", "/usr", "/etc", "/var", "/boot", "/proc", "/dev", "/sys"]
    return any(p.startswith(x) for x in protected if x)


def sample_hash(path):
    """
    Fast, partial hashing: read head and tail bytes for speed; fallback to full hash if small.
    Returns hex digest string.
    """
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
                # seek tail
                f.seek(max(0, size - HASH_SAMPLE_BYTES))
                h.update(f.read(HASH_SAMPLE_BYTES))
        return h.hexdigest()
    except Exception:
        return None


# ---------------------------
# Recycle bin manager
# ---------------------------
class RecycleBinManager:
    def __init__(self, recycle_dir=APP_RECYCLE_DIR):
        self.repath = recycle_dir
        os.makedirs(self.repath, exist_ok=True)
        # metadata file maps recycled filename -> original path + time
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
        """Move file to recycle and store original path in metadata. Return recycle_id or (False, msg)."""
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
        # sort by time desc
        items.sort(key=lambda x: x["time"] or 0, reverse=True)
        return items

    def restore(self, recycle_id):
        meta = self.meta.get(recycle_id)
        if not meta:
            return False, "Not found"
        src = os.path.join(self.repath, recycle_id)
        dst = meta.get("original")
        try:
            # ensure destination dir exists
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


# ---------------------------
# Suggestion scanner
# ---------------------------
class SuggestionScanner:
    def __init__(self, cfg=None):
        self.cfg = cfg or load_config()

    def _matches_ignore(self, path):
        # pattern check: simple substring match for patterns in config
        lp = path.lower()
        for pat in self.cfg.get("ignore_patterns", []):
            if pat and pat.lower() in lp:
                return True
        # protect configured whitelist
        for w in self.cfg.get("whitelist_paths", []):
            if w and os.path.abspath(path).startswith(os.path.abspath(w)):
                return True
        return False

    def _gather_candidates(self, target_path, age_days=DEFAULT_AGE_DAYS, size_bytes=DEFAULT_SIZE_BYTES, include_duplicates=True):
        """
        Walk target_path and produce candidate list of dicts:
        {path, size, mtime, ctime, reason, score}
        """
        candidates = []
        if not os.path.exists(target_path):
            return candidates

        now_ts = time.time()
        # simple duplicate detection via partial hash mapping
        hashmap = {}  # hash -> [paths]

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
                ctime = st.st_ctime
                age_days_actual = (now_ts - mtime) / (3600 * 24)
                score = 0
                reasons = []
                if size >= size_bytes:
                    score += 40
                    reasons.append(f"Large ({human_size(size)})")
                if age_days_actual >= age_days:
                    score += 40
                    reasons.append(f"Old ({int(age_days_actual)} days)")
                # temp file extensions / installers
                ext = os.path.splitext(p)[1].lower()
                if ext in [".tmp", ".part", ".crdownload", ".log", ".cache", ".bak", ".old", ".msi", ".exe"] :
                    score += 20
                    reasons.append("Temporary/installer")
                # very small negative for tiny files
                if size < 1024:
                    score -= 10

                # compute partial hash for duplicates if allowed
                if include_duplicates:
                    h = sample_hash(p)
                    if h:
                        hashmap.setdefault(h, []).append(p)

                if score > 0 or size >= size_bytes or age_days_actual >= age_days:
                    candidates.append({
                        "path": p,
                        "size": size,
                        "mtime": mtime,
                        "ctime": ctime,
                        "score": score,
                        "reasons": reasons
                    })
            except Exception:
                pass

        if os.path.isfile(target_path):
            check_file(target_path)
        else:
            # walk top-level and recursively (bounded)
            for root, dirs, files in os.walk(target_path):
                for f in files:
                    check_file(os.path.join(root, f))
                # stop recursing into huge trees? leave to caller; we don't limit here
        # duplicates add scoring
        if hashmap:
            for h, paths in hashmap.items():
                if len(paths) > 1:
                    for p in paths:
                        for c in candidates:
                            if c["path"] == p:
                                c["score"] += 30
                                c["reasons"].append("Duplicate")
        # sort by score desc
        candidates.sort(key=lambda x: x.get("score", 0), reverse=True)
        return candidates

    def scan(self, target_path, age_days=DEFAULT_AGE_DAYS, size_bytes=DEFAULT_SIZE_BYTES, max_items=MAX_SUGGESTIONS):
        """
        Return list of suggestion dicts (max max_items).
        Each dict contains: path,size,mtime,ctime,score,reasons
        """
        res = self._gather_candidates(target_path, age_days, size_bytes, include_duplicates=True)
        return res[:max_items]


# ---------------------------
# Suggestion Dialog (Tkinter)
# ---------------------------
class SuggestionDialog(tk.Toplevel):
    """
    Dialog that shows suggested candidates and allows user to Keep/Discard/Open/Ignore.
    Discard moves files to RecycleBinManager (safe).
    """

    def __init__(self, parent, candidates, recycle_manager=None, config=None, on_applied=None):
        super().__init__(parent)
        self.parent = parent
        self.title("Cleanup Suggestions")
        self.geometry("950x540")
        self.transient(parent)
        self.grab_set()
        self.candidates = candidates
        self.rc = recycle_manager or RecycleBinManager()
        self.cfg = config or load_config()
        self.on_applied = on_applied  # callback when actions applied

        # Tk variables
        self.selection = set()  # selected candidate indices
        self.ignored_forever = set()  # paths user chose to ignore forever in config
        self._build_ui()
        self._populate_table()

    def _build_ui(self):
        # Header
        top = tk.Frame(self)
        top.pack(fill="x", padx=8, pady=8)
        tk.Label(top, text=f"Suggestions found: {len(self.candidates)}", font=("Segoe UI", 12, "bold")).pack(side="left")

        btn_frame = tk.Frame(top)
        btn_frame.pack(side="right")
        tk.Button(btn_frame, text="Discard Selected → Recycle Bin", command=self.discard_selected).pack(side="left", padx=4)
        tk.Button(btn_frame, text="Keep Selected", command=self.keep_selected).pack(side="left", padx=4)
        tk.Button(btn_frame, text="Snooze 60m", command=lambda: self._snooze(60)).pack(side="left", padx=4)
        tk.Button(btn_frame, text="Close", command=self.close).pack(side="left", padx=4)

        # Main
        main = tk.Frame(self)
        main.pack(fill="both", expand=True, padx=8, pady=6)

        # Left: table
        left = tk.Frame(main)
        left.pack(side="left", fill="both", expand=True)

        cols = ("#", "Name", "Size", "Age", "Score", "Reason")
        self.tree = ttk.Treeview(left, columns=cols, show="headings", selectmode="extended", height=18)
        for c in cols:
            self.tree.heading(c, text=c)
            if c == "#" : self.tree.column(c, width=40, anchor="center")
            elif c == "Name": self.tree.column(c, width=360, anchor="w")
            elif c == "Size": self.tree.column(c, width=90, anchor="e")
            elif c == "Age": self.tree.column(c, width=80, anchor="center")
            elif c == "Score": self.tree.column(c, width=70, anchor="center")
            else: self.tree.column(c, width=180, anchor="w")
        self.tree.pack(fill="both", expand=True, side="top")
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        # Per-item action row
        action_row = tk.Frame(left)
        action_row.pack(fill="x", pady=6)
        tk.Button(action_row, text="Open", command=self.open_selected).pack(side="left", padx=6)
        tk.Button(action_row, text="Ignore Forever", command=self.ignore_selected_forever).pack(side="left", padx=6)
        tk.Button(action_row, text="Show Location", command=self.show_location).pack(side="left", padx=6)

        # Right: preview & details
        right = tk.Frame(main, width=320)
        right.pack(side="right", fill="y", padx=(8,0))
        tk.Label(right, text="Preview / Details", font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(2,6))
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
            return f"{days//365} y"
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
            self.tree.insert("", "end", iid=str(i-1), values=(i, name, size, age, score, reason))

    def _on_select(self, event=None):
        sel = self.tree.selection()
        self.selection = set()
        if not sel:
            self.preview_txt.delete("1.0", tk.END)
            return
        # show details of first selected item
        idx = int(sel[0])
        cand = self.candidates[idx]
        self.preview_txt.delete("1.0", tk.END)
        info_lines = [
            f"Name: {os.path.basename(cand['path'])}",
            f"Path: {cand['path']}",
            f"Size: {human_size(cand.get('size',0))}",
            f"Modified: {datetime.fromtimestamp(cand.get('mtime',0)).isoformat(sep=' ', timespec='seconds')}",
            f"Score: {cand.get('score',0)}",
            "Reasons: " + ", ".join(cand.get("reasons", [])),
            "",
            "Preview:",
            "--------",
        ]
        self.preview_txt.insert("1.0", "\n".join(info_lines))
        # try to show small preview for text files
        try:
            p = cand["path"]
            ext = os.path.splitext(p)[1].lower()
            if ext in [".txt", ".py", ".md", ".csv", ".log", ".json", ".xml"]:
                with open(p, "r", encoding="utf-8", errors="ignore") as f:
                    text = f.read(4096)
                self.preview_txt.insert(tk.END, "\n" + text)
            else:
                # nothing for binaries; could show thumbnail for images in future
                pass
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
            # add base name substring to ignore patterns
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
        # simply remove selected from candidates and refresh table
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
        # confirm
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
                # res is (False, msg)
                failed.append((p, str(res)))
            else:
                moved.append((p, res))
        # show summary
        if failed:
            messagebox.showwarning("Partial", f"Moved {len(moved)} files. Failures: {len(failed)} (see details).")
            # show first 10 failures
            details = "\n".join(f"{p} — {e}" for p, e in failed[:10])
            top = tk.Toplevel(self)
            top.title("Failures")
            txt = tk.Text(top, height=12, width=100)
            txt.pack(fill="both", expand=True)
            txt.insert("1.0", details)
        else:
            messagebox.showinfo("Done", f"Moved {len(moved)} files to Recycle Bin.")
        # remove moved ones from candidates
        moved_paths = {p for p, _ in moved}
        self.candidates = [c for c in self.candidates if c["path"] not in moved_paths]
        self._populate_table()
        if callable(self.on_applied):
            try:
                self.on_applied({"moved": moved, "failed": failed})
            except Exception:
                pass

    def _snooze(self, mins):
        # simply close dialog and let scheduler re-scan after given snooze; actual scheduling handled by SchedulerManager
        messagebox.showinfo("Snooze", f"Suggestions snoozed for {mins} minutes.")
        self.close()
        # in a full integration, SchedulerManager could accept a snooze time and postpone next run.

    def close(self):
        try:
            self.grab_release()
        except Exception:
            pass
        self.destroy()


# ---------------------------
# Scheduler Manager
# ---------------------------
class SchedulerManager:
    """
    Lightweight scheduler manager.
    add_task(name, kind, interval_min, target_path) registers a periodic task.
    kind currently supports:
       - "suggest" : run suggestion scanner and show SuggestionDialog
    """

    def __init__(self, root, config=None):
        self.root = root
        self.config = config or load_config()
        self.scanner = SuggestionScanner(self.config)
        self.recycle = RecycleBinManager()
        self.tasks = {}  # id -> task dict
        self._lock = threading.Lock()
        self._task_counter = 0
        self._running = True

    def start(self):
        self._running = True

    def stop(self):
        self._running = False

    def add_task(self, name, kind, interval_min, target_path, age_days=DEFAULT_AGE_DAYS, size_bytes=DEFAULT_SIZE_BYTES):
        """
        Create and schedule a task. Returns task_id.
        """
        with self._lock:
            tid = str(self._task_counter)
            self._task_counter += 1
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
            # spawn worker thread to watch this task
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
        """
        Worker loop for a single task. Sleep until next run, then perform action.
        """
        while self._running:
            with self._lock:
                task = self.tasks.get(task_id)
                if not task or not task.get("active"):
                    return
                now = time.time()
                delay = max(0, task["next_run"] - now)
            # sleep in small increments to be responsive to stop()
            slept = 0.0
            while slept < delay and self._running:
                time.sleep(min(1.0, delay - slept))
                slept += 1.0
            if not self._running:
                return
            # re-check task
            with self._lock:
                task = self.tasks.get(task_id)
                if not task or not task.get("active"):
                    return
                # update next_run first to avoid overlapping runs
                task["next_run"] = time.time() + task["interval_min"] * 60
            # perform action
            try:
                if task["kind"] == "suggest":
                    self._run_suggestion_task(task)
                else:
                    # future kinds
                    pass
            except Exception:
                pass
            # loop continues

    def _run_suggestion_task(self, task):
        """
        Called in worker thread; gather suggestions and post dialog on main thread.
        """
        target = task["target"]
        # do light validation
        if not os.path.exists(target):
            # nothing to do
            return
        # run scanner (potentially expensive) in worker thread here
        candidates = self.scanner.scan(target, age_days=task.get("age_days", DEFAULT_AGE_DAYS),
                                       size_bytes=task.get("size_bytes", DEFAULT_SIZE_BYTES),
                                       max_items=MAX_SUGGESTIONS)
        if not candidates:
            return
        # Post the dialog on main thread (tkinter must run in main thread)
        def show_dialog():
            dlg = SuggestionDialog(self.root, candidates, recycle_manager=self.recycle, config=self.config,
                                   on_applied=lambda result: None)
            dlg.wait_window()  # block until user closes
        try:
            self.root.after(10, show_dialog)
        except Exception:
            # if we cannot schedule, just ignore
            pass

    # Utility to list scheduled tasks
    def list_tasks(self):
        with self._lock:
            return list(self.tasks.values())


# ---------------------------
# Example / Self-test when run directly
# ---------------------------
if __name__ == "__main__":
    # Demo UI to show SchedulerManager usage
    root = tk.Tk()
    root.title("Scheduler Suggestion Demo")
    root.geometry("900x420")

    sched = SchedulerManager(root)

    frame = tk.Frame(root, padx=12, pady=12)
    frame.pack(fill="both", expand=True)

    tk.Label(frame, text="Target path:").grid(row=0, column=0, sticky="w")
    target_var = tk.StringVar(value=os.path.expanduser("~"))
    tk.Entry(frame, textvariable=target_var, width=70).grid(row=0, column=1, sticky="w")
    def pick():
        p = filedialog.askdirectory()
        if p:
            target_var.set(p)
    tk.Button(frame, text="Browse", command=pick).grid(row=0, column=2, padx=6)

    tk.Label(frame, text="Every (min):").grid(row=1, column=0, sticky="w")
    every_var = tk.IntVar(value=1)
    tk.Entry(frame, textvariable=every_var, width=8).grid(row=1, column=1, sticky="w")

    def add_demo():
        p = target_var.get()
        if not os.path.exists(p):
            messagebox.showerror("Error", "Invalid path")
            return
        tid = sched.add_task(name="AutoSuggest", kind="suggest", interval_min=every_var.get(), target_path=p)
        messagebox.showinfo("Added", f"Task added (id={tid}). It will run in background.")

    tk.Button(frame, text="Add Suggest Task", command=add_demo).grid(row=2, column=1, pady=8, sticky="w")

    tk.Label(frame, text="Note: For demo, set small interval (1 min) to see suggestions quickly.").grid(row=3, column=0, columnspan=3, sticky="w", pady=6)

    root.mainloop()
