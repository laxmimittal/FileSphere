# dashboard.py
"""
Updated dashboard for FileSphere Explorer.

Changes in this edition:
- File Manager column widths reduced so preview pane no longer overlaps Created/Modified.
- Type column shows file extension (e.g. .pdf, .txt) or 'Folder' rather than 'File'.
- Filter controls added to Duplicates, Disk Visualizer, Recycle Bin and Report views.
- Keeps all other functionality intact (recycle, copy/paste, scheduler, permissions, etc).
"""

import os
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tkinter.font import Font
from datetime import datetime
import shutil
import subprocess
import sys
import csv

# ---------- safe imports / fallbacks ----------
try:
    from themes import LIGHT, DARK
except Exception:
    LIGHT = {
        "name": "light",
        "bg": "#FAF7EE",
        "fg": "#222222",
        "accent": "#D7A96B",
        "card_bg": "#FFFFFF",
        "muted": "#6b6b6b",
        "button_bg": "#E6D4B8",
        "button_fg": "#1e1e1e",
        "tree_bg": "#FBF4E6",
        "tree_fg": "#1f1f1f",
        "even_row": "#FFF8F0",
    }
    DARK = {
        "name": "dark",
        "bg": "#111314",
        "fg": "#EAEAEA",
        "accent": "#29323a",
        "card_bg": "#1a1d20",
        "muted": "#a8a8a8",
        "button_bg": "#2a2f34",
        "button_fg": "#f4f4f4",
        "tree_bg": "#15181c",
        "tree_fg": "#eaeaea",
        "even_row": "#191c1f",
    }

# utility fallbacks (expected from your project)
try:
    from utils import human_readable_size, list_dir_recursive, top_n_dirs_by_size
except Exception:
    def human_readable_size(x):
        try:
            x = float(x)
        except Exception:
            return str(x)
        for unit in ["B","KB","MB","GB","TB"]:
            if x < 1024.0:
                if unit == "B":
                    return f"{int(x)} {unit}"
                return f"{x:3.1f} {unit}"
            x /= 1024.0
        return f"{x:.1f} PB"

    def list_dir_recursive(path, include_dirs=False):
        out = []
        for root, dirs, files in os.walk(path):
            if include_dirs:
                for d in dirs:
                    p = os.path.join(root, d)
                    try:
                        st = os.stat(p)
                        out.append({
                            "Name": d,
                            "Path": p,
                            "Type": "Folder",
                            "Size": 0,
                            "Created": datetime.fromtimestamp(st.st_ctime).strftime("%Y-%m-%d %H:%M:%S"),
                            "Modified": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
                        })
                    except Exception:
                        pass
            for f in files:
                p = os.path.join(root, f)
                try:
                    st = os.stat(p)
                    out.append({
                        "Name": f,
                        "Path": p,
                        "Type": "File",
                        "Size": st.st_size,
                        "Created": datetime.fromtimestamp(st.st_ctime).strftime("%Y-%m-%d %H:%M:%S"),
                        "Modified": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
                    })
                except Exception:
                    out.append({"Name": f, "Path": p, "Type": "File", "Size": 0, "Created": "", "Modified": ""})
        return out

    def top_n_dirs_by_size(path, n=10):
        pairs = []
        try:
            for entry in os.scandir(path):
                try:
                    if entry.is_dir(follow_symlinks=False):
                        total = 0
                        for root, dirs, files in os.walk(entry.path):
                            for ff in files:
                                try:
                                    total += os.path.getsize(os.path.join(root, ff))
                                except Exception:
                                    pass
                        pairs.append((entry.path, total))
                    else:
                        pairs.append((entry.path, os.path.getsize(entry.path)))
                except Exception:
                    pass
            pairs.sort(key=lambda x: x[1], reverse=True)
            return pairs[:n]
        except Exception:
            return []

try:
    from analyzer import analyze_files
except Exception:
    def analyze_files(files, compute_hashes_for_duplicates=True, progress_callback=None):
        return {"total_size": sum((f.get("Size", 0) for f in files)), "file_sizes": {}, "duplicate_groups": []}

try:
    from compressor import compress_to_zip, extract_zip
except Exception:
    def compress_to_zip(src, dest):
        raise RuntimeError("compressor module missing")
    def extract_zip(src, dest):
        raise RuntimeError("compressor module missing")

try:
    from recycle_bin import send_to_bin, list_bin_items, restore_item, delete_permanently
except Exception:
    def send_to_bin(p):
        try:
            home = os.path.join(os.path.expanduser("~"), ".filesphere_recycle")
            os.makedirs(home, exist_ok=True)
            base = os.path.basename(p)
            dest = os.path.join(home, base)
            os.replace(p, dest)
            return True
        except Exception:
            return False
    def list_bin_items():
        home = os.path.join(os.path.expanduser("~"), ".filesphere_recycle")
        out = []
        if not os.path.isdir(home):
            return out
        for f in os.listdir(home):
            p = os.path.join(home, f)
            try:
                st = os.stat(p)
                out.append({"stored_name": f, "name": f, "orig_path": "unknown", "size": st.st_size, "time": st.st_mtime, "path": p})
            except Exception:
                pass
        return out
    def restore_item(k):
        return False
    def delete_permanently(k):
        return False

try:
    from scheduler import Scheduler
except Exception:
    class Scheduler:
        def __init__(self): pass
        def add(self, *a, **k): return {}
        def remove(self, *a, **k): pass
        def list(self): return []
        def start(self, h): pass
        def stop(self): pass

try:
    from charts import create_pie_in, create_bar_in
except Exception:
    def create_pie_in(parent, labels, values, theme, legend_title="Items"):
        tk.Label(parent, text="Charts unavailable (matplotlib missing)", fg=theme.get("fg", "#000")).pack()
    def create_bar_in(parent, labels, values, theme, xlabel="", ylabel=""):
        tk.Label(parent, text="Charts unavailable (matplotlib missing)", fg=theme.get("fg", "#000")).pack()

try:
    from Open import open_file
except Exception:
    def open_file(p):
        try:
            if os.name == "nt":
                os.startfile(p)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", p])
            else:
                subprocess.Popen(["xdg-open", p])
        except Exception:
            messagebox.showinfo("Open", f"Can't open: {p}")

# ---------- Dashboard UI ----------
def start_app(initial_theme="light"):
    root = tk.Tk()
    root.title("✨ FileSphere Explorer")
    root.geometry("1360x840")
    root.minsize(1100, 700)

    current_theme = LIGHT if initial_theme == "light" else DARK
    scheduler = Scheduler()
    open_windows = set()
    analysis_results = {}

    # clipboard for copy/paste (list of {"path": path, "cut": bool})
    clipboard_files = []

    # fonts (increased)
    header_font = Font(family="Segoe UI", size=18, weight="bold")
    nav_font = Font(family="Segoe UI", size=13)
    card_title_font = Font(family="Segoe UI", size=16, weight="bold")
    normal_font = Font(family="Segoe UI", size=13)
    small_font = Font(family="Segoe UI", size=11)

    def t(key, fallback=None):
        return current_theme.get(key, fallback)

    def style_ttk():
        style = ttk.Style(root)
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure("Treeview", background=t("tree_bg", "#fff"), foreground=t("tree_fg", "#000"), fieldbackground=t("tree_bg", "#fff"))
        style.configure("Treeview.Heading", background=t("accent", "#ddd"), foreground=t("fg", "#000"))

    def recolor_all():
        root.configure(bg=t("bg", "#fff"))
        topbar.configure(bg=t("accent", t("bg")))
        leftbar.configure(bg=t("bg", "#fff"))
        main_area.configure(bg=t("bg", "#fff"))
        apply_style_to_widget(title_lbl, bg=t("accent", t("bg")), fg=t("fg", "#000"))
        apply_style_to_widget(progress_lbl, bg=t("accent", t("bg")), fg=t("fg", "#000"))
        for c in cards_frame.winfo_children():
            try:
                c.configure(bg=t("card_bg", "#fff"))
                for ch in c.winfo_children():
                    try:
                        ch.configure(bg=t("card_bg", "#fff"), fg=t("fg", "#000"))
                    except Exception:
                        pass
            except Exception:
                pass
        style_ttk()
        for w in list(open_windows):
            try:
                w.configure(bg=t("bg", "#fff"))
                for ch in w.winfo_children():
                    try:
                        ch.configure(bg=t("bg", "#fff"), fg=t("fg", "#000"))
                    except Exception:
                        pass
            except Exception:
                pass

    def apply_style_to_widget(w, bg=None, fg=None):
        try:
            if bg is not None: w.configure(bg=bg)
            if fg is not None: w.configure(fg=fg)
        except Exception:
            pass

    def toggle_theme():
        nonlocal current_theme
        current_theme = DARK if current_theme == LIGHT else LIGHT
        recolor_all()

    # ---------- topbar ----------
    topbar = tk.Frame(root, bg=t("accent", "#d7a96b"), height=60)
    topbar.pack(fill="x", side="top")

    title_lbl = tk.Label(topbar, text="FileSphere Explorer", font=header_font, bg=t("accent", "#d7a96b"), fg=t("fg", "#000"))
    title_lbl.pack(side="left", padx=12)

    folder_var = tk.StringVar(value=os.path.expanduser("~"))
    folder_entry = tk.Entry(topbar, textvariable=folder_var, width=80, relief="flat", bg=t("tree_bg", "#fff"), fg=t("tree_fg", "#000"))
    folder_entry.pack(side="left", padx=(12, 6))

    def browse_folder():
        d = filedialog.askdirectory(initialdir=folder_var.get())
        if d: folder_var.set(d)

    browse_btn = tk.Button(topbar, text="📁 Browse", command=browse_folder, relief="flat", bg=t("button_bg", "#eee"), fg=t("button_fg", "#000"))
    browse_btn.pack(side="left", padx=6)

    def start_analyze(folder):
        nonlocal analysis_results
        if not os.path.isdir(folder):
            messagebox.showerror("Analyze", "Choose valid folder")
            return
        def worker():
            try:
                progress_lbl.configure(text="Analyzing... 0%")
                files = list(list_dir_recursive(folder, include_dirs=False))
                def cb(pct, msg):
                    try:
                        root.after(0, lambda: progress_lbl.configure(text=f"{msg} {pct}%"))
                    except Exception:
                        pass
                res = analyze_files(files, compute_hashes_for_duplicates=True, progress_callback=cb)
                analysis_results.clear()
                analysis_results.update(res)
                root.after(0, lambda: progress_lbl.configure(text="Analysis complete."))
                messagebox.showinfo("Analyze", "Analysis finished")
            except Exception as e:
                root.after(0, lambda: progress_lbl.configure(text=""))
                messagebox.showerror("Analyze error", str(e))
        threading.Thread(target=worker, daemon=True).start()

    analyze_btn = tk.Button(topbar, text="📊 Analyze", command=lambda: start_analyze(folder_var.get()), relief="flat", bg=t("button_bg", "#eee"))
    analyze_btn.pack(side="left", padx=6)

    progress_lbl = tk.Label(topbar, text="", bg=t("accent", "#d7a96b"), fg=t("fg", "#000"))
    progress_lbl.pack(side="left", padx=8)

    theme_btn = tk.Button(topbar, text="🌓 Theme", command=toggle_theme, relief="flat", bg=t("button_bg", "#eee"))
    theme_btn.pack(side="right", padx=12)

    # ---------- left nav ----------
    leftbar = tk.Frame(root, width=160, bg=t("bg", "#fff"))
    leftbar.pack(side="left", fill="y")

    for n in ["Home", "Explore", "Analyze", "Tools", "Settings"]:
        lbl = tk.Label(leftbar, text=n, font=nav_font, bg=t("bg", "#fff"), fg=t("fg", "#000"), anchor="w")
        lbl.pack(fill="x", padx=12, pady=(12 if n == "Home" else 6, 0))

    # ---------- main area with cards ----------
    main_area = tk.Frame(root, bg=t("bg", "#fff"))
    main_area.pack(side="left", fill="both", expand=True, padx=12, pady=12)

    cards_frame = tk.Frame(main_area, bg=t("bg", "#fff"))
    cards_frame.pack(fill="both", expand=True)

    # grid configuration: 4 columns x 2 rows - make rows/cols expand evenly
    for i in range(4):
        cards_frame.columnconfigure(i, weight=1, uniform="cards")
    for r in range(2):
        cards_frame.rowconfigure(r, weight=1, uniform="cards")

    # helper to create a large card
    def make_card_grid(parent, row, col, icon, title, subtitle, btn_text, command, bgcolor=None):
        card_bg = bgcolor or t("card_bg", "#fff")
        outer = tk.Frame(parent, bg=card_bg, bd=1, relief="flat")
        outer.grid(row=row, column=col, sticky="nsew", padx=12, pady=12)
        # set minimum height to make cards large
        min_height = 240
        outer.grid_propagate(False)
        outer.update_idletasks()
        outer.configure(height=min_height)
        inner = tk.Frame(outer, bg=card_bg)
        inner.pack(fill="both", expand=True, padx=16, pady=12)
        top = tk.Frame(inner, bg=card_bg)
        top.pack(fill="x", pady=(0,8))
        icon_lbl = tk.Label(top, text=icon, font=Font(size=28), bg=card_bg, fg=t("fg", "#000"))
        icon_lbl.pack(side="left", padx=(0,12))
        title_lbl = tk.Label(top, text=title, font=card_title_font, bg=card_bg, fg=t("fg", "#000"))
        title_lbl.pack(side="left", anchor="n")
        sub = tk.Label(inner, text=subtitle, font=normal_font, bg=card_bg, fg=t("muted", t("fg", "#000")))
        sub.pack(anchor="w", pady=(6, 14))
        btn = tk.Button(inner, text=btn_text, command=command, bg=t("button_bg", "#eee"))
        btn.pack(anchor="w")
        return outer

    pastel = {"pink": "#FFF0F3", "blue": "#F0FBFF", "mint": "#F0FFF5", "lavender": "#F6F2FF", "sandy": "#FFFAF0", "peach": "#FFF8F0"}

    # register top-level windows
    def register_top(win):
        open_windows.add(win)
        def on_close():
            try: open_windows.remove(win)
            except Exception: pass
            try: win.destroy()
            except Exception: pass
        win.protocol("WM_DELETE_WINDOW", on_close)
        try:
            win.configure(bg=t("bg", "#fff"))
        except Exception:
            pass

    # small helper - get extension like ".pdf" or "Folder"
    def type_for_path(path):
        try:
            if os.path.isdir(path):
                return "Folder"
            _, ext = os.path.splitext(path)
            return ext.lower() if ext else "file"
        except Exception:
            return "file"

    # reusable filter categories
    FILTERS = {
        "All": None,
        "Images": (".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"),
        "PDF": (".pdf",),
        "Text": (".txt", ".log", ".py", ".md", ".csv"),
        "Video": (".mp4", ".mov", ".mkv", ".avi", ".wmv"),
        "Office": (".docx", ".doc", ".xlsx", ".xls", ".pptx", ".ppt"),
        "Archives": (".zip", ".rar", ".7z", ".tar", ".gz"),
        "Others": ()
    }

    # ---------- Feature windows ----------
    def open_file_manager():
        """
        Enhanced File Manager:
        - left: file tree (table)
        - top: path entry + filter + sort controls
        - right: preview pane
        """
        # Optional preview libraries used gracefully; local import to avoid hard dependency
        try:
            from PIL import Image, ImageTk
        except Exception:
            Image = None
            ImageTk = None
        try:
            import PyPDF2
        except Exception:
            PyPDF2 = None
        try:
            import cv2
        except Exception:
            cv2 = None

        win = tk.Toplevel(root); win.title("File Manager"); win.geometry("1000x620"); register_top(win)
        tframe = tk.Frame(win, bg=t("bg", "#fff")); tframe.pack(fill="x", padx=8, pady=6)
        path_var_local = tk.StringVar(value=folder_var.get())
        ent = tk.Entry(tframe, textvariable=path_var_local, width=80, bg=t("tree_bg", "#fff"), fg=t("tree_fg", "#000"), relief="flat")
        ent.pack(side="left", padx=6)

        def browse_local():
            d = filedialog.askdirectory(initialdir=path_var_local.get())
            if d:
                path_var_local.set(d)
                load_tree()
        tk.Button(tframe, text="Browse", command=browse_local, bg=t("button_bg", "#eee")).pack(side="left", padx=4)
        tk.Button(tframe, text="Delete → Recycle", command=lambda: delete_selected(tree), bg=t("button_bg", "#eee")).pack(side="left", padx=4)

        # Filter & Sort controls
        filter_var = tk.StringVar(value="All")
        sort_var = tk.StringVar(value="Name A→Z")
        tk.Label(tframe, text="Filter:", bg=t("bg", "#fff")).pack(side="left", padx=(12,0))
        filter_cb = ttk.Combobox(tframe, values=list(FILTERS.keys()), textvariable=filter_var, width=12, state="readonly")
        filter_cb.pack(side="left", padx=6)
        tk.Label(tframe, text="Sort:", bg=t("bg", "#fff")).pack(side="left", padx=(8,0))
        sort_cb = ttk.Combobox(tframe, values=["Name A→Z","Name Z→A","Size ↑", "Size ↓", "Created ↑", "Created ↓", "Modified ↑", "Modified ↓"], textvariable=sort_var, width=14, state="readonly")
        sort_cb.pack(side="left", padx=6)

        # Use place for layout: tree left 72% width, preview right 28% width
        left_holder = tk.Frame(win, bg=t("bg", "#fff"))
        left_holder.place(relx=0.0, rely=0.12, relwidth=0.72, relheight=0.76)
        preview_frame = tk.Frame(win, bg=t("bg", "#fff"))
        preview_frame.place(relx=0.72, rely=0.12, relwidth=0.28, relheight=0.76)

        cols = ("Name", "Path", "Type", "Size", "Created", "Modified")
        tree = ttk.Treeview(left_holder, columns=cols, show="headings", selectmode="extended")
        # Reduced column widths to make room for preview pane
        tree.heading("Name", text="Name"); tree.column("Name", width=200, anchor="w")
        tree.heading("Path", text="Path"); tree.column("Path", width=340, anchor="w")
        tree.heading("Type", text="Type"); tree.column("Type", width=90, anchor="center")
        tree.heading("Size", text="Size"); tree.column("Size", width=90, anchor="e")
        tree.heading("Created", text="Created"); tree.column("Created", width=140, anchor="w")
        tree.heading("Modified", text="Modified"); tree.column("Modified", width=140, anchor="w")
        tree.pack(fill="both", expand=True, padx=8, pady=6)

        vsb = ttk.Scrollbar(left_holder, orient="vertical", command=tree.yview)
        vsb.place(relx=0.995, rely=0.12, relheight=0.76, anchor="ne")
        tree.configure(yscrollcommand=vsb.set)

        preview_title = tk.Label(preview_frame, text="Preview", font=card_title_font, bg=t("bg", "#fff"), fg=t("fg", "#000"))
        preview_title.pack(anchor="nw", padx=6, pady=(6,4))
        preview_canvas = tk.Canvas(preview_frame, bg=t("card_bg", "#fff"), width=240, height=160, bd=1, relief="sunken")
        preview_canvas.pack(padx=8, pady=6)
        preview_text = tk.Text(preview_frame, height=12, wrap="word", bg=t("bg", "#fff"), fg=t("fg", "#000"))
        preview_text.pack(fill="both", expand=True, padx=8, pady=(4,8))
        preview_img_ref = {"img": None}

        def clear_preview():
            try:
                preview_canvas.delete("all")
            except Exception:
                pass
            try:
                preview_text.delete("1.0", "end")
            except Exception:
                pass
            preview_img_ref["img"] = None

        def get_meta_text(p):
            try:
                st = os.stat(p)
                sz = human_readable_size(st.st_size)
                created = datetime.fromtimestamp(st.st_ctime).strftime("%Y-%m-%d %H:%M:%S")
                modified = datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
                return f"Path: {p}\nSize: {sz}\nCreated: {created}\nModified: {modified}"
            except Exception:
                return f"Path: {p}"

        def show_image_preview(p):
            clear_preview()
            if Image is None or ImageTk is None:
                preview_text.insert("1.0", "Install Pillow for image previews.")
                preview_text.insert("end", "\n\n" + get_meta_text(p))
                return
            try:
                img = Image.open(p)
                img.thumbnail((240, 160))
                tkimg = ImageTk.PhotoImage(img)
                preview_canvas.create_image(120, 80, image=tkimg)
                preview_img_ref["img"] = tkimg
                preview_text.insert("1.0", get_meta_text(p))
            except Exception as e:
                preview_text.insert("1.0", f"Image preview failed: {e}\n\n")
                preview_text.insert("end", get_meta_text(p))

        def show_text_preview(p):
            clear_preview()
            try:
                with open(p, "r", encoding="utf-8", errors="ignore") as f:
                    data = f.read(4000)
                preview_text.insert("1.0", data)
                preview_text.insert("end", "\n\n" + get_meta_text(p))
            except Exception as e:
                preview_text.insert("1.0", f"Text preview failed: {e}\n\n")
                preview_text.insert("end", get_meta_text(p))

        def show_pdf_preview(p):
            clear_preview()
            if PyPDF2:
                try:
                    with open(p, "rb") as f:
                        reader = PyPDF2.PdfReader(f)
                        if reader.pages:
                            page = reader.pages[0]
                            text = page.extract_text() or ""
                            preview_text.insert("1.0", text[:4000])
                        else:
                            preview_text.insert("1.0", "PDF has no pages.")
                    preview_text.insert("end", "\n\n" + get_meta_text(p))
                    return
                except Exception:
                    pass
            preview_text.insert("1.0", "PDF preview not available (install PyPDF2 for better previews).")
            preview_text.insert("end", "\n\n" + get_meta_text(p))

        def show_video_frame_preview(p):
            clear_preview()
            if cv2:
                try:
                    cap = cv2.VideoCapture(p)
                    ok, frame = cap.read()
                    cap.release()
                    if ok and frame is not None:
                        import numpy as np
                        frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                        if Image is None or ImageTk is None:
                            preview_text.insert("1.0", "Install Pillow to display video frames.")
                            preview_text.insert("end", "\n\n" + get_meta_text(p))
                            return
                        img = Image.fromarray(frame)
                        img.thumbnail((240,160))
                        tkimg = ImageTk.PhotoImage(img)
                        preview_canvas.create_image(120,80, image=tkimg)
                        preview_img_ref["img"] = tkimg
                        preview_text.insert("1.0", get_meta_text(p))
                        return
                except Exception:
                    pass
            preview_text.insert("1.0", "Video preview not available (install opencv-python or frame read failed).")
            preview_text.insert("end", "\n\n" + get_meta_text(p))

        # load tree content (with filters & sort)
        def load_tree():
            tree.delete(*tree.get_children())
            p = path_var_local.get()
            if not os.path.isdir(p):
                return
            files = list(list_dir_recursive(p, include_dirs=False))
            # apply filter
            filt_name = filter_var.get()
            allowed = FILTERS.get(filt_name, None)
            if filt_name == "Others":
                # Others = files not in any other category
                known = set(sum([list(v) for k,v in FILTERS.items() if k not in ("All","Others")], []))
                filtered = []
                for f in files:
                    ext = os.path.splitext(f.get("Name",""))[1].lower()
                    if ext not in known:
                        filtered.append(f)
            else:
                if allowed is None:
                    filtered = files
                else:
                    filtered = [f for f in files if os.path.splitext(f.get("Name",""))[1].lower() in allowed]
            # sort
            sort_key = sort_var.get()
            def keyfn(item):
                if "Name" in item:
                    name = item.get("Name","").lower()
                else:
                    name = ""
                if sort_key.startswith("Name"):
                    base = name
                elif sort_key.startswith("Size"):
                    base = item.get("Size",0)
                elif sort_key.startswith("Created"):
                    try:
                        base = datetime.strptime(item.get("Created","1970-01-01 00:00:00"), "%Y-%m-%d %H:%M:%S")
                    except Exception:
                        base = datetime.fromtimestamp(0)
                elif sort_key.startswith("Modified"):
                    try:
                        base = datetime.strptime(item.get("Modified","1970-01-01 00:00:00"), "%Y-%m-%d %H:%M:%S")
                    except Exception:
                        base = datetime.fromtimestamp(0)
                else:
                    base = name
                return base
            reverse = False
            if sort_key.endswith("Z") or sort_key.endswith("↓"):
                reverse = True
            try:
                filtered.sort(key=keyfn, reverse=reverse)
            except Exception:
                pass

            for f in filtered:
                created = f.get("Created") or ""
                modified = f.get("Modified") or ""
                name = f.get("Name", "")
                ext = os.path.splitext(name)[1].lower() or ("Folder" if f.get("Type") == "Folder" else "")
                tree.insert("", "end", values=(name, f.get("Path"), ext or "Folder", human_readable_size(f.get("Size", 0)), created, modified))

        def move_to_recycle(paths):
            moved = 0
            failed = []
            for p in paths:
                try:
                    if send_to_bin(p):
                        moved += 1
                    else:
                        failed.append(p)
                except Exception as e:
                    failed.append(f"{p} — {e}")
            return moved, failed

        def delete_selected(t):
            sels = t.selection()
            if not sels:
                return
            confirm = messagebox.askyesno("Recycle", f"Move {len(sels)} selected to Recycle Bin?")
            if not confirm:
                return
            paths = []
            for iid in sels:
                vals = t.item(iid, "values")
                if vals and vals[1]:
                    paths.append(vals[1])
            moved, failed = move_to_recycle(paths)
            if moved:
                messagebox.showinfo("Recycle", f"Moved {moved} items.")
            if failed:
                messagebox.showwarning("Partial failure", f"Failed to move {len(failed)} items.")
            load_tree()

        # ---------- context menu commands ----------
        def open_path(path):
            try:
                open_file(path)
            except Exception:
                messagebox.showerror("Open", f"Unable to open {path}")

        def edit_path(path):
            try:
                if sys.platform.startswith("win"):
                    subprocess.Popen(["notepad", path])
                elif sys.platform == "darwin":
                    subprocess.Popen(["open", "-e", path])
                else:
                    subprocess.Popen(["xdg-open", path])
            except Exception:
                try:
                    open_file(path)
                except Exception:
                    messagebox.showerror("Edit", f"Can't open editor for {path}")

        def copy_selected():
            nonlocal clipboard_files
            clipboard_files.clear()
            for iid in tree.selection():
                vals = tree.item(iid, "values")
                if not vals: continue
                p = vals[1]
                if p:
                    clipboard_files.append({"path": p, "cut": False})
            if clipboard_files:
                messagebox.showinfo("Copy", f"Copied {len(clipboard_files)} item(s) to clipboard")

        def cut_selected():
            nonlocal clipboard_files
            clipboard_files.clear()
            for iid in tree.selection():
                vals = tree.item(iid, "values")
                if not vals: continue
                p = vals[1]
                if p:
                    clipboard_files.append({"path": p, "cut": True})
            if clipboard_files:
                messagebox.showinfo("Cut", f"Cut {len(clipboard_files)} item(s) to clipboard (will move on paste)")

        def paste_to(target_folder=None):
            nonlocal clipboard_files
            if not clipboard_files:
                messagebox.showinfo("Paste", "Clipboard empty")
                return
            if target_folder is None:
                target_folder = path_var_local.get()
            if not os.path.isdir(target_folder):
                messagebox.showerror("Paste", "Target is not a folder")
                return
            moved = 0
            copied = 0
            failed = []
            for entry in list(clipboard_files):
                src = entry["path"]
                cut_flag = entry.get("cut", False)
                if not os.path.exists(src):
                    failed.append(src); continue
                base = os.path.basename(src)
                dest = os.path.join(target_folder, base)
                # name collision handling
                if os.path.exists(dest):
                    name, ext = os.path.splitext(base)
                    dest = os.path.join(target_folder, f"{name} (copy){ext}")
                try:
                    if cut_flag:
                        os.replace(src, dest)
                        moved += 1
                        try:
                            clipboard_files.remove(entry)
                        except Exception:
                            pass
                    else:
                        if os.path.isdir(src):
                            shutil.copytree(src, dest)
                        else:
                            shutil.copy2(src, dest)
                        copied += 1
                except Exception as e:
                    failed.append(f"{src} — {e}")
            msg = []
            if moved: msg.append(f"Moved {moved} item(s).")
            if copied: msg.append(f"Copied {copied} item(s).")
            if failed: msg.append(f"Failed: {len(failed)}")
            messagebox.showinfo("Paste", " ".join(msg))
            load_tree()

        def show_in_explorer(path):
            try:
                if os.name == "nt":
                    subprocess.Popen(f'explorer /select,"{path}"')
                elif sys.platform == "darwin":
                    subprocess.Popen(["open", "-R", path])
                else:
                    parent = os.path.dirname(path) or "."
                    subprocess.Popen(["xdg-open", parent])
            except Exception:
                messagebox.showerror("Show", f"Cannot reveal {path}")

        # build context menu
        ctx_menu = tk.Menu(win, tearoff=0)
        ctx_menu.add_command(label="Open", command=lambda: menu_action("open"))
        ctx_menu.add_command(label="Edit", command=lambda: menu_action("edit"))
        ctx_menu.add_separator()
        ctx_menu.add_command(label="Copy", command=copy_selected)
        ctx_menu.add_command(label="Cut", command=cut_selected)
        ctx_menu.add_command(label="Paste", command=lambda: paste_to(path_var_local.get()))
        ctx_menu.add_separator()
        ctx_menu.add_command(label="Delete → Recycle Bin", command=lambda: menu_action("delete"))
        ctx_menu.add_separator()
        ctx_menu.add_command(label="Show in Explorer", command=lambda: menu_action("reveal"))

        def menu_action(action):
            sel = tree.selection()
            if not sel:
                return
            if action == "paste":
                paste_to(path_var_local.get())
                return
            paths = []
            for iid in sel:
                vals = tree.item(iid, "values")
                if not vals: continue
                p = vals[1]
                if p: paths.append(p)
            if not paths:
                return
            if action == "open":
                for p in paths: open_path(p)
            elif action == "edit":
                for p in paths: edit_path(p)
            elif action == "delete":
                moved, failed = move_to_recycle(paths)
                if moved: messagebox.showinfo("Recycle", f"Moved {moved} items.")
                if failed: messagebox.showwarning("Partial failure", f"Failed for {len(failed)} items.")
                load_tree()
            elif action == "reveal":
                for p in paths: show_in_explorer(p)

        # show context menu on right click; also select row under cursor
        def on_right_click(event):
            row = tree.identify_row(event.y)
            if row:
                tree.selection_set(row)
            else:
                tree.selection_remove(tree.selection())
            try:
                ctx_menu.tk_popup(event.x_root, event.y_root)
            finally:
                ctx_menu.grab_release()

        # double click to open
        def on_double(evt):
            item = tree.identify_row(evt.y)
            if not item: return
            vals = tree.item(item, "values")
            if not vals: return
            p = vals[1]
            if os.path.exists(p):
                open_path(p)

        # keyboard shortcuts inside file manager: Ctrl+C, Ctrl+X, Ctrl+V, Delete
        def on_key(event):
            if (event.state & 0x4) and event.keysym.lower() == "c":  # Ctrl+C
                copy_selected()
            elif (event.state & 0x4) and event.keysym.lower() == "x":  # Ctrl+X
                cut_selected()
            elif (event.state & 0x4) and event.keysym.lower() == "v":  # Ctrl+V
                paste_to(path_var_local.get())
            elif event.keysym == "Delete":
                delete_selected(tree)

        def on_select_preview(event=None):
            clear_preview()
            sel = tree.selection()
            if not sel:
                return
            vals = tree.item(sel[0], "values")
            if not vals:
                return
            path = vals[1]
            ext = os.path.splitext(path)[1].lower()
            if ext in (".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"):
                show_image_preview(path)
            elif ext in (".txt", ".log", ".py", ".md", ".csv"):
                show_text_preview(path)
            elif ext == ".pdf":
                show_pdf_preview(path)
            elif ext in (".mp4", ".mov", ".mkv", ".avi", ".wmv"):
                show_video_frame_preview(path)
            else:
                preview_text.insert("1.0", "No preview available for this file type.\n\n" + get_meta_text(path))

        tree.bind("<Button-3>", on_right_click)   # right click
        tree.bind("<Double-1>", on_double)
        tree.bind("<<TreeviewSelect>>", on_select_preview)
        tree.bind_all("<Key>", on_key, add="+")   # global keybinds while file manager window open

        # refresh when filter/sort changed
        def on_filter_sort_change(*a):
            threading.Thread(target=load_tree, daemon=True).start()
        filter_cb.bind("<<ComboboxSelected>>", on_filter_sort_change)
        sort_cb.bind("<<ComboboxSelected>>", on_filter_sort_change)

        load_tree(); style_ttk()

    def open_compressor():
        win = tk.Toplevel(root); win.title("Compressor / Extractor"); win.geometry("760x420"); register_top(win)
        frm = tk.Frame(win, bg=t("bg", "#fff")); frm.pack(fill="both", expand=True, padx=12, pady=12)
        src_var = tk.StringVar(); out_var = tk.StringVar(value=os.path.expanduser("~"))
        tk.Label(frm, text="Source (file/folder)", bg=t("bg", "#fff"), fg=t("fg", "#000")).grid(row=0, column=0, sticky="w")
        tk.Entry(frm, textvariable=src_var, width=64, bg=t("tree_bg", "#fff"), fg=t("tree_fg", "#000")).grid(row=0, column=1, padx=8)
        def pick_source():
            p = filedialog.askopenfilename() or filedialog.askdirectory()
            if p: src_var.set(p)
        tk.Button(frm, text="Browse", command=pick_source, bg=t("button_bg", "#eee")).grid(row=0, column=2, padx=6)
        tk.Label(frm, text="Output dir", bg=t("bg", "#fff"), fg=t("fg", "#000")).grid(row=1, column=0, sticky="w", pady=(8,0))
        tk.Entry(frm, textvariable=out_var, width=64, bg=t("tree_bg", "#fff"), fg=t("tree_fg", "#000")).grid(row=1, column=1, padx=8, pady=(8,0))
        def pick_out():
            d = filedialog.askdirectory(initialdir=out_var.get());
            if d: out_var.set(d)
        tk.Button(frm, text="Choose", command=pick_out, bg=t("button_bg", "#eee")).grid(row=1, column=2, padx=6, pady=(8,0))
        def do_zip():
            src = src_var.get().strip()
            if not src: messagebox.showerror("Source", "Choose source"); return
            dest = filedialog.asksaveasfilename(defaultextension=".zip", filetypes=[("ZIP", "*.zip")])
            if not dest: return
            def work():
                try:
                    compress_to_zip(src, dest); messagebox.showinfo("Done", f"Created {dest}")
                except Exception as e: messagebox.showerror("Error", str(e))
            threading.Thread(target=work, daemon=True).start()
        def do_unzip():
            z = filedialog.askopenfilename(filetypes=[("ZIP", "*.zip")])
            if not z: return
            def work():
                try:
                    extract_zip(z, out_var.get() or os.getcwd()); messagebox.showinfo("Done", "Extracted")
                except Exception as e: messagebox.showerror("Error", str(e))
            threading.Thread(target=work, daemon=True).start()
        row = tk.Frame(frm, bg=t("bg", "#fff")); row.grid(row=2, column=0, columnspan=3, pady=14)
        tk.Button(row, text="Make ZIP", command=do_zip, bg=t("button_bg", "#eee")).pack(side="left", padx=6)
        tk.Button(row, text="Extract ZIP", command=do_unzip, bg=t("button_bg", "#eee")).pack(side="left", padx=6)
        style_ttk()

    def open_recycle_bin():
        win = tk.Toplevel(root); win.title("Recycle Bin"); win.geometry("860x480"); register_top(win)
        topf = tk.Frame(win, bg=t("bg", "#fff")); topf.pack(fill="x", padx=8, pady=6)
        # add filter control
        filter_var = tk.StringVar(value="All")
        tk.Label(topf, text="Filter:", bg=t("bg", "#fff")).pack(side="left", padx=(0,6))
        fcb = ttk.Combobox(topf, values=list(FILTERS.keys()), textvariable=filter_var, width=12, state="readonly")
        fcb.pack(side="left", padx=(0,8))

        # include Type column
        tv = ttk.Treeview(win, columns=("name", "type", "orig", "size", "time", "path"), show="headings")
        tv.heading("name", text="Name")
        tv.heading("type", text="Type")
        tv.heading("orig", text="Original Path")
        tv.heading("size", text="Size")
        tv.heading("time", text="Deleted Time")
        tv.column("name", width=200)
        tv.column("type", width=80, anchor="center")
        tv.column("orig", width=360)
        tv.column("size", width=100, anchor="e")
        tv.column("time", width=120)
        tv.pack(fill="both", expand=True, padx=8, pady=6)

        def refresh():
            tv.delete(*tv.get_children())
            items = list_bin_items()
            # apply filter
            filt = filter_var.get()
            allowed = FILTERS.get(filt, None)
            if filt == "Others":
                known = set(sum([list(v) for k,v in FILTERS.items() if k not in ("All","Others")], []))
                new = []
                for it in items:
                    ext = os.path.splitext(it.get("name", ""))[1].lower()
                    if ext not in known:
                        new.append(it)
                items = new
            elif allowed is not None:
                items = [it for it in items if os.path.splitext(it.get("name",""))[1].lower() in allowed]
            for it in items:
                ts = datetime.fromtimestamp(it.get("time")).strftime("%Y-%m-%d %H:%M:%S") if it.get("time") else ""
                # determine type from stored path if present, else from name
                p = it.get("path") or it.get("orig_path") or ""
                typ = type_for_path(p) if p else os.path.splitext(it.get("name",""))[1].lower() or "file"
                tv.insert("", "end", iid=it.get("stored_name"), values=(it.get("name"), typ, it.get("orig_path"), human_readable_size(it.get("size", 0)), ts, it.get("path")))

        refresh()

        def restore_sel():
            for iid in tv.selection():
                restore_item(iid)
            refresh()

        def delete_sel():
            if not tv.selection(): return
            if not messagebox.askyesno("Permanent", "Delete permanently?"): return
            for iid in tv.selection(): delete_permanently(iid)
            refresh()

        btnf = tk.Frame(win, bg=t("bg", "#fff")); btnf.pack(fill="x", padx=8, pady=(0,8))
        tk.Button(btnf, text="Restore", command=restore_sel, bg=t("button_bg", "#eee")).pack(side="left", padx=6)
        tk.Button(btnf, text="Delete Permanently", command=delete_sel, bg=t("button_bg", "#eee")).pack(side="left", padx=6)

        def on_filter_change(*a):
            refresh()
        fcb.bind("<<ComboboxSelected>>", on_filter_change)
        style_ttk()

    def open_scheduler():
        win = tk.Toplevel(root); win.title("Scheduler"); win.geometry("780x480"); register_top(win)
        frm = tk.Frame(win, bg=t("bg", "#fff")); frm.pack(fill="both", expand=True, padx=8, pady=8)
        name_var = tk.StringVar(value="Auto Cleanup"); kind_var = tk.StringVar(value="cleanup"); mins_var = tk.StringVar(value="60"); path_var_local = tk.StringVar(value=os.path.expanduser("~"))
        tk.Label(frm, text="Task name:", bg=t("bg", "#fff"), fg=t("fg", "#000")).grid(row=0, column=0, sticky="w")
        tk.Entry(frm, textvariable=name_var).grid(row=0, column=1, padx=6)
        tk.Label(frm, text="Kind:", bg=t("bg", "#fff"), fg=t("fg", "#000")).grid(row=0, column=2, sticky="w")
        ttk.Combobox(frm, values=["cleanup", "compress"], textvariable=kind_var, width=12, state="readonly").grid(row=0, column=3, padx=6)
        tk.Label(frm, text="Every (min):", bg=t("bg", "#fff"), fg=t("fg", "#000")).grid(row=1, column=0, sticky="w", pady=(6,0))
        tk.Entry(frm, textvariable=mins_var, width=8).grid(row=1, column=1, sticky="w", pady=(6,0))
        tk.Label(frm, text="Target Path:", bg=t("bg", "#fff"), fg=t("fg", "#000")).grid(row=2, column=0, sticky="w", pady=(6,0))
        tk.Entry(frm, textvariable=path_var_local, width=60).grid(row=2, column=1, columnspan=2, pady=(6,0))
        def pick_t():
            d = filedialog.askdirectory(initialdir=path_var_local.get())
            if d: path_var_local.set(d)
        tk.Button(frm, text="Browse", command=pick_t, bg=t("button_bg", "#eee")).grid(row=2, column=3, padx=6, pady=(6,0))
        def add_task():
            try:
                every = int(mins_var.get())
            except Exception:
                messagebox.showerror("Minutes", "Provide integer minutes"); return
            tsk = scheduler.add(name=name_var.get(), kind=kind_var.get(), when=None, every_minutes=every, args={"path": path_var_local.get()})
            messagebox.showinfo("Scheduler", f"Added task #{tsk.get('id', 'n/a')}")
            refresh_list()
        tk.Button(frm, text="Add Task", command=add_task, bg=t("button_bg", "#eee")).grid(row=3, column=1, pady=8)
        tree = ttk.Treeview(frm, columns=("id","name","kind","every"), show="headings")
        tree.heading("id", text="ID"); tree.heading("name", text="Name"); tree.heading("kind", text="Kind"); tree.heading("every", text="Every(min)")
        tree.grid(row=4, column=0, columnspan=4, sticky="nsew", pady=(8,0)); frm.grid_rowconfigure(4, weight=1)
        def refresh_list():
            tree.delete(*tree.get_children())
            for t in scheduler.list():
                tree.insert("", "end", iid=str(t.get("id")), values=(t.get("id"), t.get("name"), t.get("kind"), t.get("every_minutes", "-")))
        refresh_list()
        def remove_sel():
            for iid in tree.selection(): scheduler.remove(int(iid))
            refresh_list()
        tk.Button(frm, text="Remove Selected", command=remove_sel, bg=t("button_bg", "#eee")).grid(row=5, column=0, pady=8)
        try: scheduler.start(lambda task: None)
        except Exception: pass
        style_ttk()

    def open_visualizer():
        p = folder_var.get()
        if not os.path.isdir(p):
            messagebox.showinfo("Visualizer", "Select a valid folder"); return
        win = tk.Toplevel(root); win.title("Disk Visualizer"); win.geometry("980x600"); register_top(win)

        holder = tk.Frame(win, bg=t("bg", "#fff")); holder.pack(fill="both", expand=True, padx=8, pady=8)

        # header with path and refresh/export buttons and filter control
        header = tk.Frame(holder, bg=t("bg", "#fff"))
        header.pack(fill="x", padx=6, pady=(0,6))
        tk.Label(header, text=f"Top items under: {p}", bg=t("bg", "#fff"), fg=t("fg", "#000"), font=normal_font).pack(side="left", padx=(0,8))
        btn_frame = tk.Frame(header, bg=t("bg", "#fff"))
        btn_frame.pack(side="right")
        refresh_btn = tk.Button(btn_frame, text="🔄 Refresh", bg=t("button_bg", "#eee"))
        refresh_btn.pack(side="left", padx=6)
        export_csv_btn = tk.Button(btn_frame, text="📄 Export CSV", bg=t("button_bg", "#eee"))
        export_csv_btn.pack(side="left", padx=6)
        export_pdf_btn = tk.Button(btn_frame, text="📘 Export PDF", bg=t("button_bg", "#eee"))
        export_pdf_btn.pack(side="left", padx=6)

        # Filter control (uses common FILTERS mapping) + Sort control
        filter_var = tk.StringVar(value="All")
        tk.Label(header, text="Filter:", bg=t("bg", "#fff")).pack(side="right", padx=(8,0))
        filter_cb = ttk.Combobox(header, values=list(FILTERS.keys()), textvariable=filter_var, width=12, state="readonly")
        filter_cb.pack(side="right", padx=(0,6))

        sort_var = tk.StringVar(value="Name A→Z")
        tk.Label(header, text="Sort:", bg=t("bg", "#fff")).pack(side="right", padx=(8,0))
        sort_cb = ttk.Combobox(header, values=["Name A→Z","Name Z→A","Size ↑", "Size ↓", "Created ↑", "Created ↓", "Modified ↑", "Modified ↓"], textvariable=sort_var, width=14, state="readonly")
        sort_cb.pack(side="right", padx=(0,6))

        # We'll populate additional extension choices dynamically (e.g. ".pdf", ".txt")
        # Treeview table for top items - include Type column
        cols = ("Name", "Type", "Path", "Size", "Created", "Modified")
        tv = ttk.Treeview(holder, columns=cols, show="headings")
        for c in cols:
            tv.heading(c, text=c)
            if c == "Path":
                tv.column(c, width=420, anchor="w")
            elif c == "Name":
                tv.column(c, width=200, anchor="w")
            elif c == "Type":
                tv.column(c, width=80, anchor="center")
            elif c == "Size":
                tv.column(c, width=120, anchor="e")
            else:
                tv.column(c, width=140, anchor="w")
        tv.pack(fill="both", expand=True, padx=6, pady=6)

        vsb = ttk.Scrollbar(holder, orient="vertical", command=tv.yview)
        vsb.place(relx=0.995, rely=0.20, relheight=0.74, anchor="ne")
        tv.configure(yscrollcommand=vsb.set)

        # helper to get created/modified times for directories (use earliest file times if directory)
        def get_times_for_path(pth):
            try:
                st = os.stat(pth)
                return (datetime.fromtimestamp(st.st_ctime).strftime("%Y-%m-%d %H:%M:%S"),
                        datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"))
            except Exception:
                # For directories, fallback to earliest/ latest within
                try:
                    c_min = None; m_max = None
                    for root, dirs, files in os.walk(pth):
                        for name in files:
                            fp = os.path.join(root, name)
                            try:
                                st = os.stat(fp)
                                c = st.st_ctime; m = st.st_mtime
                                if c_min is None or c < c_min: c_min = c
                                if m_max is None or m > m_max: m_max = m
                            except Exception:
                                pass
                    if c_min:
                        return (datetime.fromtimestamp(c_min).strftime("%Y-%m-%d %H:%M:%S"),
                                datetime.fromtimestamp(m_max or c_min).strftime("%Y-%m-%d %H:%M:%S"))
                except Exception:
                    pass
            return ("", "")

        # helper to find top files matching a filter under root
        def collect_top_files(root_dir, allowed_exts=None, explicit_ext=None, others=False, limit=200):
            """
            If explicit_ext provided (like '.pdf') or allowed_exts is a tuple/list, collect files matching it.
            If others=True, collect files whose ext not in known categories.
            Returns list of (path, size).
            """
            results = []
            known_exts = set(sum([list(v) for k,v in FILTERS.items() if k not in ("All","Others")], []))
            for rt, dirs, files in os.walk(root_dir):
                for fn in files:
                    try:
                        fp = os.path.join(rt, fn)
                        ext = os.path.splitext(fn)[1].lower()
                        if explicit_ext:
                            if ext != explicit_ext: continue
                        elif others:
                            if ext in known_exts: continue
                        elif allowed_exts is not None:
                            if ext not in allowed_exts: continue
                        # accept this file
                        try:
                            sz = os.path.getsize(fp)
                        except Exception:
                            sz = 0
                        results.append((fp, sz))
                    except Exception:
                        continue
            results.sort(key=lambda x: x[1], reverse=True)
            return results[:limit]

        def populate_dynamic_exts(items):
            """Discover extensions in the provided items and update the filter combobox with them."""
            exts = set()
            for path_item, size in items:
                if os.path.isfile(path_item):
                    name = os.path.basename(path_item)
                    ext = os.path.splitext(name)[1].lower()
                    if ext:
                        exts.add(ext)
            sorted_exts = sorted(exts)
            base_keys = list(FILTERS.keys())
            additions = []
            for e in sorted_exts:
                if e and e not in base_keys:
                    additions.append(e)
            values = base_keys + additions
            try:
                filter_cb.configure(values=values)
            except Exception:
                pass

        def populate_table():
            tv.delete(*tv.get_children())
            # get top-level items (folders/files) to extract dynamic extensions (so user sees available exts)
            top_items = top_n_dirs_by_size(p, n=200)
            populate_dynamic_exts(top_items)

            filt = filter_var.get()
            allowed = FILTERS.get(filt, None)

            # If user selected All -> show top folders/files (previous behaviour)
            # If user selected explicit extension (like ".pdf") OR allowed is a tuple (named category),
            # then we will search recursively for files that match and show top files by size.
            searching_files = False
            explicit_ext = None
            others_flag = False
            allowed_exts = None

            if filt == "Others":
                searching_files = True
                others_flag = True
            elif filt.startswith("."):
                searching_files = True
                explicit_ext = filt.lower()
            elif allowed is not None:
                # If allowed is a tuple of extensions, we will search files matching those extensions.
                searching_files = True
                allowed_exts = tuple(allowed)

            if not searching_files:
                # keep older behaviour: show top-level items (folders + files)
                items = top_items[:50]
                if not items:
                    tv.insert("", "end", values=("No items found", "", p, human_readable_size(0), "", ""))
                    return
                rows = []
                for path_item, size in items:
                    try:
                        name = os.path.basename(path_item) or path_item
                        typ = "Folder" if os.path.isdir(path_item) else (os.path.splitext(name)[1].lower() or "file")
                        created, modified = get_times_for_path(path_item)
                        rows.append((path_item, name, typ, size, created, modified))
                    except Exception:
                        continue
            else:
                # collect matching files recursively
                files = collect_top_files(p, allowed_exts=allowed_exts, explicit_ext=explicit_ext, others=others_flag, limit=200)
                if not files:
                    tv.insert("", "end", values=("No matching files found", "", "", human_readable_size(0), "", ""))
                    return
                rows = []
                for fp, sz in files:
                    try:
                        name = os.path.basename(fp)
                        ext = os.path.splitext(name)[1].lower() or "file"
                        created, modified = get_times_for_path(fp)
                        rows.append((fp, name, ext, sz, created, modified))
                    except Exception:
                        continue

            # apply sorting
            sort_key = sort_var.get()
            def row_key(r):
                # r: (path, name, typ_or_ext, size, created, modified)
                if sort_key.startswith("Name"):
                    return r[1].lower()
                if sort_key.startswith("Size"):
                    return r[3]
                if sort_key.startswith("Created"):
                    try:
                        return datetime.strptime(r[4] or "1970-01-01 00:00:00", "%Y-%m-%d %H:%M:%S")
                    except Exception:
                        return datetime.fromtimestamp(0)
                if sort_key.startswith("Modified"):
                    try:
                        return datetime.strptime(r[5] or "1970-01-01 00:00:00", "%Y-%m-%d %H:%M:%S")
                    except Exception:
                        return datetime.fromtimestamp(0)
                return r[1].lower()

            reverse = False
            if sort_key.endswith("Z") or sort_key.endswith("↓"):
                reverse = True
            try:
                rows.sort(key=row_key, reverse=reverse)
            except Exception:
                pass

            # insert into treeview
            for path_item, name, typ, size, created, modified in rows:
                tv.insert("", "end", values=(name, typ, path_item, human_readable_size(size), created, modified))

        def export_csv_action():
            items = []
            for iid in tv.get_children():
                items.append(tv.item(iid, "values"))
            if not items:
                messagebox.showinfo("Export", "Nothing to export")
                return
            path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
            if not path: return
            try:
                with open(path, "w", newline="", encoding="utf-8") as f:
                    writer = csv.writer(f)
                    writer.writerow(cols)
                    for row in items:
                        writer.writerow(row)
                messagebox.showinfo("Export", f"Exported {len(items)} rows to {path}")
            except Exception as e:
                messagebox.showerror("Export failed", str(e))

        def export_pdf_action():
            # minimal PDF export using reportlab if available
            try:
                from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table
                from reportlab.lib.styles import getSampleStyleSheet
            except Exception:
                messagebox.showerror("PDF", "reportlab not installed")
                return
            items = [tv.item(iid, "values") for iid in tv.get_children()]
            if not items:
                messagebox.showinfo("Export", "Nothing to export")
                return
            path = filedialog.asksaveasfilename(defaultextension=".pdf", filetypes=[("PDF", "*.pdf")])
            if not path: return
            try:
                doc = SimpleDocTemplate(path)
                styles = getSampleStyleSheet()
                elems = [Paragraph(f"Disk visualizer report for {p}", styles["Title"]), Spacer(1, 12)]
                data = [cols]
                for r in items:
                    data.append([str(x) for x in r])
                elems.append(Table(data))
                doc.build(elems)
                messagebox.showinfo("Export", f"Exported to {path}")
            except Exception as e:
                messagebox.showerror("Export failed", str(e))

        refresh_btn.configure(command=lambda: threading.Thread(target=populate_table, daemon=True).start())
        export_csv_btn.configure(command=export_csv_action)
        export_pdf_btn.configure(command=export_pdf_action)
        filter_cb.bind("<<ComboboxSelected>>", lambda e: threading.Thread(target=populate_table, daemon=True).start())
        sort_cb.bind("<<ComboboxSelected>>", lambda e: threading.Thread(target=populate_table, daemon=True).start())

        populate_table()
        style_ttk()

    def open_duplicates():
        p = folder_var.get()
        if not os.path.isdir(p):
            messagebox.showinfo("Duplicates", "Choose valid folder first"); return
        win = tk.Toplevel(root); win.title("Duplicates"); win.geometry("1000x560"); register_top(win)
        container = tk.Frame(win, bg=t("bg", "#fff")); container.pack(fill="both", expand=True, padx=8, pady=8)
        instr = tk.Label(container, text="Right-click a row to Delete (send to Recycle Bin) or Keep (mark). Double-click to open.", bg=t("bg", "#fff"), fg=t("muted", t("fg", "#000")))
        instr.pack(anchor="w", padx=6, pady=(0,6))

        # filter control for duplicates
        filter_var = tk.StringVar(value="All")
        topf = tk.Frame(container, bg=t("bg", "#fff")); topf.pack(fill="x", padx=6, pady=(0,6))
        tk.Label(topf, text="Filter:", bg=t("bg", "#fff")).pack(side="left")
        fcb = ttk.Combobox(topf, values=list(FILTERS.keys()), textvariable=filter_var, width=12, state="readonly")
        fcb.pack(side="left", padx=(6,8))

        cols = ("Group", "Name", "Type", "Path", "Size", "Created", "Modified")
        tree = ttk.Treeview(container, columns=cols, show="headings", selectmode="extended")
        for c in cols:
            tree.heading(c, text=c)
            if c == "Path": tree.column(c, width=460, anchor="w")
            elif c == "Name": tree.column(c, width=240, anchor="w")
            elif c == "Type": tree.column(c, width=80, anchor="center")
            elif c == "Size": tree.column(c, width=90, anchor="e")
            else: tree.column(c, width=120, anchor="w")
        tree.pack(fill="both", expand=True, padx=6, pady=6)
        toolbar = tk.Frame(container, bg=t("bg", "#fff")); toolbar.pack(fill="x", pady=(0,8), padx=6)
        refresh_btn = tk.Button(toolbar, text="🔄 Refresh (Rescan)", bg=t("button_bg", "#eee")); refresh_btn.pack(side="left", padx=4)
        delete_btn = tk.Button(toolbar, text="🗑 Delete Selected", bg=t("button_bg", "#eee")); delete_btn.pack(side="left", padx=4)
        keep_btn = tk.Button(toolbar, text="✅ Keep Selected (mark)", bg=t("button_bg", "#eee")); keep_btn.pack(side="left", padx=4)
        item_to_path = {}
        tree.tag_configure("kept", background=t("even_row", "#f0f0f0"))
        tree.tag_configure("groupheader", font=card_title_font)

        def populate_from_scan():
            tree.delete(*tree.get_children()); item_to_path.clear()
            progress_lbl.configure(text="Scanning for duplicates... 0%"); win.update_idletasks()
            files = list(list_dir_recursive(p, include_dirs=False))
            def progress_cb(pct, msg):
                try: root.after(0, lambda: progress_lbl.configure(text=f"{msg} {pct}%"))
                except Exception: pass
            try:
                res = analyze_files(files, compute_hashes_for_duplicates=True, progress_callback=progress_cb)
            except Exception as e:
                progress_lbl.configure(text=""); messagebox.showerror("Duplicates", f"Analysis failed: {e}"); return
            dups = res.get("duplicate_groups", [])
            if not dups:
                progress_lbl.configure(text="No duplicates found."); tree.insert("", "end", values=("", "No duplicates found", "", "", "", "", "")); return

            # filter selection
            filt = filter_var.get()
            allowed = FILTERS.get(filt, None)

            for gi, g in enumerate(dups, start=1):
                header_iid = tree.insert("", "end", values=(f"Group {gi}", "", "", "", human_readable_size(g.get("size",0)), "", ""), tags=("groupheader",))
                for pth in g.get("paths", []):
                    name = os.path.basename(pth)
                    ext = os.path.splitext(name)[1].lower()
                    typ = type_for_path(pth)
                    # apply filter: if file and ext doesn't match skip
                    if filt == "Others":
                        known = set(sum([list(v) for k,v in FILTERS.items() if k not in ("All","Others")], []))
                        if ext in known:
                            continue
                    elif allowed is not None:
                        if os.path.isfile(pth) and ext not in allowed:
                            continue
                    try:
                        st = os.stat(pth)
                        mtime = datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
                        ctime = datetime.fromtimestamp(st.st_ctime).strftime("%Y-%m-%d %H:%M:%S")
                        sz = human_readable_size(st.st_size if os.path.isfile(pth) else 0)
                    except Exception:
                        mtime = ""; ctime = ""; sz = human_readable_size(0)
                    iid = tree.insert("", "end", values=(gi, name, typ, pth, sz, ctime, mtime))
                    item_to_path[iid] = (gi, pth)
            progress_lbl.configure(text="Duplicates scan complete."); win.update_idletasks()

        def on_right_click(event):
            row = tree.identify_row(event.y)
            if not row: return
            tree.selection_set(row)
            menu = tk.Menu(win, tearoff=0)
            menu.add_command(label="Open file", command=open_selected_files)
            menu.add_separator()
            menu.add_command(label="Keep (mark)", command=keep_selected)
            menu.add_command(label="Delete → Recycle Bin", command=delete_selected)
            try:
                menu.tk_popup(event.x_root, event.y_root)
            finally:
                menu.grab_release()

        def open_selected_files():
            for iid in tree.selection():
                vals = tree.item(iid, "values")
                if not vals: continue
                path = vals[3]
                if path and os.path.exists(path): open_file(path)

        def keep_selected():
            sel = tree.selection()
            if not sel: messagebox.showinfo("Keep", "Select files to mark as kept."); return
            for iid in sel:
                vals = tree.item(iid,"values")
                if not vals: continue
                if "kept" in tree.item(iid, "tags"):
                    tags = list(tree.item(iid, "tags")); tags = [x for x in tags if x != "kept"]; tree.item(iid, tags=tags)
                else:
                    tree.item(iid, tags=("kept",))
            messagebox.showinfo("Keep", f"Marked {len(sel)} item(s) as kept.")

        def delete_selected():
            sel = tree.selection()
            if not sel: messagebox.showinfo("Delete", "Select duplicates to delete (move to Recycle Bin)."); return
            to_delete = []
            for iid in sel:
                vals = tree.item(iid, "values")
                if not vals: continue
                path = vals[3]
                if path: to_delete.append((iid, path))
            if not to_delete: messagebox.showinfo("Delete", "No valid files selected."); return
            preview = "\n".join(p for _, p in to_delete[:10]) + ("\n... (and more)" if len(to_delete) > 10 else "")
            if not messagebox.askyesno("Confirm Delete", f"About to move {len(to_delete)} files to Recycle Bin:\n{preview}\nProceed?"):
                return
            failed = []; moved = 0
            for iid, path in to_delete:
                try:
                    ok = send_to_bin(path)
                    if ok:
                        moved += 1
                        try: tree.delete(iid); item_to_path.pop(iid, None)
                        except Exception: pass
                    else:
                        failed.append(path)
                except Exception as e:
                    failed.append(f"{path} — {e}")
            if failed:
                messagebox.showwarning("Partial failure", f"Some files could not be moved:\n" + "\n".join(failed[:10]))
            else:
                messagebox.showinfo("Deleted", f"Moved {moved} files to Recycle Bin.")

        refresh_btn.configure(command=lambda: threading.Thread(target=populate_from_scan, daemon=True).start())
        delete_btn.configure(command=delete_selected)
        keep_btn.configure(command=keep_selected)
        tree.bind("<Button-3>", on_right_click)
        tree.bind("<Double-1>", lambda e: open_selected_files())
        fcb.bind("<<ComboboxSelected>>", lambda e: threading.Thread(target=populate_from_scan, daemon=True).start())
        threading.Thread(target=populate_from_scan, daemon=True).start()
        style_ttk()

    def open_report():
        if not analysis_results:
            messagebox.showinfo("Report", "Run Analyze first")
            return

        win = tk.Toplevel(root)
        win.title("Report")
        win.geometry("980x620")
        register_top(win)

        holder = tk.Frame(win, bg=t("bg", "#fff"))
        holder.pack(fill="both", expand=True, padx=8, pady=8)

        # Filter for report
        topf = tk.Frame(holder, bg=t("bg", "#fff"))
        topf.pack(fill="x", padx=6, pady=(0, 8))
        filter_var = tk.StringVar(value="All")
        tk.Label(topf, text="Filter:", bg=t("bg", "#fff")).pack(side="left")
        fcb = ttk.Combobox(topf, values=list(FILTERS.keys()), textvariable=filter_var, width=12, state="readonly")
        fcb.pack(side="left", padx=(6, 8))

        # chart container (we will redraw inside this)
        chart_area = tk.Frame(holder, bg=t("bg", "#fff"))
        chart_area.pack(fill="both", expand=True)

        current_canvas = {"canvas": None, "fig": None, "ax": None, "msg": None}

        def build_pairs_for_filter(filt_name):
            pairs = sorted(analysis_results.get("file_sizes", {}).items(), key=lambda x: x[1], reverse=True)
            allowed = FILTERS.get(filt_name, None)
            if filt_name == "Others":
                known = set(sum([list(v) for k, v in FILTERS.items() if k not in ("All", "Others")], []))
                pairs = [p for p in pairs if os.path.splitext(p[0])[1].lower() not in known]
            elif allowed is not None:
                pairs = [p for p in pairs if os.path.splitext(p[0])[1].lower() in allowed]
            return pairs

        def clear_chart_area():
            # destroy previous canvas or message label
            if current_canvas["canvas"] is not None:
                try:
                    current_canvas["canvas"].get_tk_widget().destroy()
                except Exception:
                    pass
                current_canvas["canvas"] = None
                current_canvas["fig"] = None
                current_canvas["ax"] = None
            if current_canvas["msg"] is not None:
                try:
                    current_canvas["msg"].destroy()
                except Exception:
                    pass
                current_canvas["msg"] = None

        def draw_chart():
            clear_chart_area()

            filt = filter_var.get()
            pairs = build_pairs_for_filter(filt)

            if not pairs:
                lbl = tk.Label(chart_area, text=f"No files found for filter: {filt}", bg=t("bg", "#fff"),
                               fg=t("muted", t("fg", "#000")), font=normal_font)
                lbl.pack(padx=12, pady=12)
                current_canvas["msg"] = lbl
                return

            # prepare labels and values (top 9 + other)
            top_pairs = pairs[:9]
            other_total = sum(v for _, v in pairs[9:])
            labels = [os.path.basename(p) or p for p, _ in top_pairs]
            values = [v for _, v in top_pairs]
            if other_total:
                labels.append("Other")
                values.append(other_total)

            total = sum(values) if values else 1.0

            # build legend labels that include percentage
            legend_labels = []
            for lab, val in zip(labels, values):
                perc = (val / total) * 100 if total else 0.0
                # Show percentage in legend (Files) area only
                legend_labels.append(f"{lab} — {perc:.1f}%")

            try:
                import matplotlib.pyplot as plt
                from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

                fig, ax = plt.subplots(figsize=(9.2, 6))
                fig.patch.set_facecolor(t("bg", "#fff"))
                ax.set_facecolor(t("bg", "#fff"))

                # Choose a colormap but let matplotlib decide colors; add white edge for visual separation
                wedges, _ = ax.pie(
                    values,
                    labels=None,  # NO labels on slices to avoid overlap
                    startangle=90,
                    wedgeprops=dict(width=0.9, edgecolor="white", linewidth=1.0),
                )

                # Set position to leave room for legend
                ax.set_position([0.04, 0.12, 0.58, 0.76])

                # Legend on the right showing filenames and percentage
                ax.legend(
                    wedges,
                    legend_labels,
                    title="Files",
                    loc="center left",
                    bbox_to_anchor=(0.88, 0.5),
                    fontsize=10,
                    title_fontsize=11,
                    frameon=True,
                    fancybox=True,
                    framealpha=0.95,
                )

                ax.set_title("File Size Distribution", color=t("fg", "#000"), fontsize=14, pad=20)

                canvas = FigureCanvasTkAgg(fig, master=chart_area)
                canvas.draw()
                canvas.get_tk_widget().pack(fill="both", expand=True)
                current_canvas["canvas"] = canvas
                current_canvas["fig"] = fig
                current_canvas["ax"] = ax

            except Exception as e:
                lbl = tk.Label(chart_area, text=f"Report error: {e}", bg=t("bg", "#fff"), fg=t("fg", "#000"))
                lbl.pack(padx=10, pady=10)
                current_canvas["msg"] = lbl

        # initial draw
        draw_chart()

        # when filter changes, redraw in-place
        def on_filter_change(event=None):
            draw_chart()

        fcb.bind("<<ComboboxSelected>>", on_filter_change)
        style_ttk()

    def open_permissions():
        """
        Advanced Permission Editor supporting octal and symbolic modes.
        """
        import stat
        import os
        import subprocess
        import threading
        from tkinter import ttk

        def is_windows():
            return os.name == "nt"

        def octal_str_to_mode(s):
            try:
                s = s.strip()
                if s.startswith("0o"):
                    return int(s, 8)
                if s.startswith("0"):
                    return int(s, 8)
                return int(s, 8)
            except Exception:
                return None

        def mode_to_rwx(mode):
            is_dir = stat.S_ISDIR(mode)
            perm = []
            mapping = [(stat.S_IRUSR, "r"), (stat.S_IWUSR, "w"), (stat.S_IXUSR, "x"),
                       (stat.S_IRGRP, "r"), (stat.S_IWGRP, "w"), (stat.S_IXGRP, "x"),
                       (stat.S_IROTH, "r"), (stat.S_IWOTH, "w"), (stat.S_IXOTH, "x")]
            for bit, ch in mapping:
                perm.append(ch if (mode & bit) else "-")
            typ = "d" if is_dir else "-"
            octal = oct(mode & 0o777)
            return f"{typ}{''.join(perm)}", octal

        def apply_octal_to_path(path, mode_int):
            if is_windows():
                try:
                    owner_write = bool(mode_int & stat.S_IWUSR)
                    if owner_write:
                        os.chmod(path, stat.S_IWRITE)
                    else:
                        os.chmod(path, stat.S_IREAD)
                    return True, None
                except Exception as e:
                    return False, str(e)
            else:
                try:
                    os.chmod(path, mode_int)
                    return True, None
                except Exception:
                    return False, str(e)

        def parse_symbolic_and_apply(current_mode_int, symbolic, apply_fn):
            mode = current_mode_int & 0o777
            parts = [p.strip() for p in symbolic.split(",") if p.strip()]
            for part in parts:
                import re
                m = re.match(r"^([ugoa]+)([=+\-])([rwx]+)$", part)
                if not m:
                    raise ValueError(f"Unsupported symbolic part: {part}")
                who, op, perms = m.groups()
                perm_mask = 0
                if "r" in perms:
                    if "u" in who: perm_mask |= stat.S_IRUSR
                    if "g" in who: perm_mask |= stat.S_IRGRP
                    if "o" in who: perm_mask |= stat.S_IROTH
                    if "a" in who: perm_mask |= (stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
                if "w" in perms:
                    if "u" in who: perm_mask |= stat.S_IWUSR
                    if "g" in who: perm_mask |= stat.S_IWGRP
                    if "o" in who: perm_mask |= stat.S_IWOTH
                    if "a" in who: perm_mask |= (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH)
                if "x" in perms:
                    if "u" in who: perm_mask |= stat.S_IXUSR
                    if "g" in who: perm_mask |= stat.S_IXGRP
                    if "o" in who: perm_mask |= stat.S_IXOTH
                    if "a" in who: perm_mask |= (stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

                if op == "=":
                    who_mask = 0
                    if "u" in who: who_mask |= (stat.S_IRUSR | stat.S_IWUSR | stat.S_IXUSR)
                    if "g" in who: who_mask |= (stat.S_IRGRP | stat.S_IWGRP | stat.S_IXGRP)
                    if "o" in who: who_mask |= (stat.S_IROTH | stat.S_IWOTH | stat.S_IXOTH)
                    mode = (mode & ~who_mask) | (perm_mask & who_mask)
                elif op == "+":
                    mode = mode | perm_mask
                elif op == "-":
                    mode = mode & ~perm_mask
            return mode

        def is_valid_symbolic(s):
            import re
            return bool(re.match(r"^([ugoa]+[=+\-][rwx]+)(,([ugoa]+[=+\-][rwx]+))*$", s.strip()))

        # UI
        win = tk.Toplevel(root)
        win.title("Permission Editor")
        win.geometry("840x480")
        register_top(win)

        frm = tk.Frame(win, bg=t("bg", "#fff"))
        frm.pack(fill="both", expand=True, padx=10, pady=10)

        tk.Label(frm, text="Target file/folder:", bg=t("bg", "#fff"), fg=t("fg", "#000")).grid(row=0, column=0, sticky="w")
        target_var = tk.StringVar(value=os.path.expanduser("~"))
        ent_target = tk.Entry(frm, textvariable=target_var, width=68, bg=t("tree_bg", "#fff"), fg=t("tree_fg", "#000"))
        ent_target.grid(row=0, column=1, padx=6, sticky="w")

        def browse_target():
            from tkinter import filedialog
            p = filedialog.askopenfilename()
            if not p:
                p = filedialog.askdirectory()
            if p:
                target_var.set(p)

        tk.Button(frm, text="Browse", command=browse_target, bg=t("button_bg", "#eee")).grid(row=0, column=2, padx=6)

        mode_type_var = tk.StringVar(value="octal")
        rb_octal = tk.Radiobutton(frm, text="Octal", variable=mode_type_var, value="octal", bg=t("bg", "#fff"))
        rb_symbolic = tk.Radiobutton(frm, text="Symbolic", variable=mode_type_var, value="symbolic", bg=t("bg", "#fff"))
        rb_octal.grid(row=1, column=0, sticky="w", pady=(8, 0))
        rb_symbolic.grid(row=1, column=1, sticky="w", pady=(8, 0))

        tk.Label(frm, text="Permission:", bg=t("bg", "#fff"), fg=t("fg", "#000")).grid(row=2, column=0, sticky="w", pady=(8, 0))
        mode_var = tk.StringVar(value="755")
        ent_mode = tk.Entry(frm, textvariable=mode_var, width=28, bg=t("tree_bg", "#fff"), fg=t("tree_fg", "#000"))
        ent_mode.grid(row=2, column=1, sticky="w", pady=(8, 0))

        recursive_var = tk.BooleanVar(value=False)
        chk_recursive = tk.Checkbutton(frm, text="Apply recursively (for folders)", variable=recursive_var, bg=t("bg", "#fff"))
        chk_recursive.grid(row=3, column=1, sticky="w", pady=(6, 0))

        preview_frame = tk.LabelFrame(frm, text="Preview (first 200 items)", bg=t("bg", "#fff"))
        preview_frame.grid(row=4, column=0, columnspan=3, sticky="nsew", pady=(12, 0))
        frm.rowconfigure(4, weight=1)
        preview_cols = ("Name", "Current", "Proposed", "Path")
        preview_tv = ttk.Treeview(preview_frame, columns=preview_cols, show="headings", height=12)
        for c in preview_cols:
            preview_tv.heading(c, text=c)
            if c == "Path":
                preview_tv.column(c, width=360, anchor="w")
            elif c == "Name":
                preview_tv.column(c, width=220, anchor="w")
            else:
                preview_tv.column(c, width=120, anchor="w")
        preview_tv.pack(fill="both", expand=True, padx=6, pady=6)

        btn_frame = tk.Frame(frm, bg=t("bg", "#fff"))
        btn_frame.grid(row=5, column=0, columnspan=3, pady=(8, 0))

        status_var = tk.StringVar(value="")
        status_lbl = tk.Label(frm, textvariable=status_var, bg=t("bg", "#fff"), fg="red")
        status_lbl.grid(row=6, column=0, columnspan=3, sticky="w", pady=(6, 0))

        last_snapshot = {}

        def snapshot_paths_for_restore(paths):
            nonlocal last_snapshot
            last_snapshot = {}
            for p in paths:
                try:
                    st = os.stat(p)
                    last_snapshot[p] = st.st_mode & 0o777
                except Exception:
                    last_snapshot[p] = None

        def do_restore():
            if not last_snapshot:
                messagebox.showinfo("Restore", "No previous snapshot available in this session.")
                return
            if not messagebox.askyesno("Restore", f"Restore permissions for {len(last_snapshot)} items?"):
                return
            failed = []
            for p, old in last_snapshot.items():
                if old is None:
                    continue
                ok, err = apply_octal_to_path(p, old)
                if not ok:
                    failed.append((p, err))
            if failed:
                messagebox.showwarning("Restore", f"Some restores failed: {len(failed)}")
            else:
                messagebox.showinfo("Restore", "Permissions restored (best-effort).")
            do_preview()

        def collect_target_items(base_path, recursive, limit=200):
            if not os.path.exists(base_path):
                return []
            items = []
            if os.path.isfile(base_path):
                return [base_path]
            for root, dirs, files in os.walk(base_path):
                for d in dirs:
                    items.append(os.path.join(root, d))
                    if len(items) >= limit:
                        return items
                for f in files:
                    items.append(os.path.join(root, f))
                    if len(items) >= limit:
                        return items
                if not recursive:
                    break
            return items

        def compute_proposed_mode_for_path(path, mode_str, mode_type):
            try:
                st = os.stat(path)
                current = st.st_mode & 0o777
            except Exception as e:
                return None, f"stat failed: {e}"

            if mode_type == "octal":
                m = octal_str_to_mode(mode_str)
                if m is None:
                    return None, "Invalid octal"
                return m & 0o777, None

            if not is_valid_symbolic(mode_str):
                return None, "Invalid symbolic format"
            try:
                new_mode = parse_symbolic_and_apply(current, mode_str, None)
                return new_mode & 0o777, None
            except Exception as e:
                return None, f"Symbolic parse error: {e}"

        def do_preview():
            status_var.set("")
            preview_tv.delete(*preview_tv.get_children())
            target = target_var.get().strip()
            if not target or not os.path.exists(target):
                status_var.set("Select a valid file or folder first.")
                return
            items = collect_target_items(target, recursive_var.get(), limit=200)
            if not items:
                status_var.set("No items found.")
                return
            for p in items:
                try:
                    st = os.stat(p)
                    cur_rwx, cur_oct = mode_to_rwx(st.st_mode)
                except Exception:
                    cur_rwx = ""; cur_oct = ""
                proposed, err = compute_proposed_mode_for_path(p, mode_var.get().strip(), mode_type_var.get())
                prop_rwx = ""
                prop_oct = ""
                if proposed is not None:
                    prop_rwx, prop_oct = mode_to_rwx(proposed)
                else:
                    prop_rwx = "-"
                name = os.path.basename(p)
                preview_tv.insert("", "end", values=(name, f"{cur_rwx} {cur_oct}", f"{prop_rwx} {prop_oct}", p))
            status_var.set(f"Previewing {len(items)} items (first 200).")
            snapshot_paths_for_restore(items)

        def do_apply():
            target = target_var.get().strip()
            if not target or not os.path.exists(target):
                messagebox.showerror("Apply", "Select a valid file or folder first.")
                return
            if mode_type_var.get() == "octal":
                m = octal_str_to_mode(mode_var.get().strip())
                if m is None:
                    messagebox.showerror("Apply", "Invalid octal permission. Use e.g. 755 or 0644.")
                    return
            else:
                if not is_valid_symbolic(mode_var.get().strip()):
                    messagebox.showerror("Apply", "Invalid symbolic permission. Use forms like u+x,g-w,o=r")
                    return

            if not messagebox.askyesno("Confirm",
                                       "Apply permissions now? This is irreversible (you can use Restore to revert during this session)."):
                return

            items = []
            if os.path.isfile(target):
                items = [target]
            else:
                if recursive_var.get():
                    for root, dirs, files in os.walk(target):
                        for d in dirs: items.append(os.path.join(root, d))
                        for f in files: items.append(os.path.join(root, f))
                else:
                    for entry in os.scandir(target):
                        items.append(entry.path)

            snapshot_paths_for_restore(items)
            status_var.set("Applying permissions...")

            def worker():
                failed = []
                applied_count = 0
                for p in items:
                    try:
                        try:
                            st = os.stat(p)
                            current = st.st_mode & 0o777
                        except Exception:
                            current = 0
                        if mode_type_var.get() == "octal":
                            target_mode = octal_str_to_mode(mode_var.get().strip())
                        else:
                            try:
                                target_mode = parse_symbolic_and_apply(current, mode_var.get().strip(), None)
                            except Exception as e:
                                failed.append((p, f"symbolic parse: {e}"))
                                continue

                        if target_mode is None:
                            failed.append((p, "computed target mode is invalid"))
                            continue

                        ok, err = apply_octal_to_path(p, target_mode)
                        if not ok:
                            if is_windows() and mode_type_var.get() == "symbolic":
                                try:
                                    if (target_mode & stat.S_IWUSR):
                                        res = subprocess.run(["icacls", p, "/grant", "Users:(M)"], capture_output=True,
                                                             text=True)
                                        if res.returncode == 0:
                                            applied_count += 1
                                            continue
                                except Exception:
                                    pass
                            failed.append((p, err or "unknown"))
                        else:
                            applied_count += 1
                    except Exception as e:
                        failed.append((p, str(e)))

                def done_ui():
                    if failed:
                        messagebox.showwarning("Apply finished",
                                               f"Applied: {applied_count}. Failures: {len(failed)} (first shown).")
                        example = "\n".join(f"{p} — {e}" for p, e in failed[:10])
                        show = tk.Toplevel(win)
                        show.title("Failures")
                        txt = tk.Text(show, height=12, width=100)
                        txt.pack(fill="both", expand=True)
                        txt.insert("1.0", example)
                    else:
                        messagebox.showinfo("Apply finished", f"Successfully applied to {applied_count} items.")
                    status_var.set(f"Apply finished. Applied: {applied_count}. Failed: {len(failed)}")
                    do_preview()
                root.after(10, done_ui)

            threading.Thread(target=worker, daemon=True).start()

        btn_preview = tk.Button(btn_frame, text="Preview", command=do_preview, bg=t("button_bg", "#eee"))
        btn_preview.pack(side="left", padx=6)
        btn_apply = tk.Button(btn_frame, text="Apply", command=do_apply, bg=t("button_bg", "#eee"))
        btn_apply.pack(side="left", padx=6)
        btn_restore = tk.Button(btn_frame, text="Restore previous (session only)", command=do_restore,
                                bg=t("button_bg", "#eee"))
        btn_restore.pack(side="left", padx=6)
        btn_close = tk.Button(btn_frame, text="Close", command=win.destroy, bg=t("button_bg", "#eee"))
        btn_close.pack(side="left", padx=6)

        style_ttk()
        do_preview()

    # ---------- create and place 8 large cards ----------
    cards_info = [
        ("📁", "File Manager", "Manage and open files", "Manage", open_file_manager, pastel.get("pink") if (pastel := {"pink": "#FFF0F3", "blue": "#F0FBFF", "mint": "#F0FFF5", "lavender": "#F6F2FF", "sandy": "#FFFAF0", "peach": "#FFF8F0"}) else "#FFF0F3"),
        ("🗜️", "File Compressor", "ZIP / TAR / Extract", "Compress", open_compressor, pastel.get("blue")),
        ("🗑️", "Recycle Bin", "Restore or permanently delete", "Manage", open_recycle_bin, pastel.get("mint")),
        ("⏰", "Scheduler", "Automate tasks (cleanup/compress)", "Create", open_scheduler, pastel.get("lavender")),
        ("📊", "Disk Visualizer", "Top folders by size (table)", "View", open_visualizer, pastel.get("sandy")),
        ("🔍", "Duplicates", "Find duplicate files", "Scan", open_duplicates, pastel.get("peach")),
        ("📈", "Reports", "Analysis reports & charts", "View", open_report, pastel.get("blue")),
        ("🔐", "Permission Editor", "Change file/folder perms", "Edit", open_permissions, pastel.get("pink")),
    ]

    r = 0; c = 0
    for icon, title, subtitle, btn_text, cmd, color in cards_info:
        make_card_grid(cards_frame, r, c, icon, title, subtitle, btn_text, cmd, bgcolor=color)
        c += 1
        if c >= 4:
            c = 0; r += 1

    recolor_all()
    root.mainloop()

if __name__ == "__main__":
    start_app()
