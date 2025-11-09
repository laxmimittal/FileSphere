import os
import json
import shutil
import time
from pathlib import Path

BIN_DIR = os.path.join(Path.home(), ".filesphere_recycle")
META_FILE = os.path.join(BIN_DIR, "meta.json")

def _ensure_bin():
    os.makedirs(BIN_DIR, exist_ok=True)
    if not os.path.exists(META_FILE):
        with open(META_FILE, "w", encoding="utf-8") as f:
            json.dump({"items": []}, f)

def _load_meta():
    _ensure_bin()
    with open(META_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def _save_meta(meta):
    with open(META_FILE, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)

def send_to_bin(path):
    _ensure_bin()
    if not os.path.exists(path):
        return False
    base = os.path.basename(path)
    ts = int(time.time())
    new_name = f"{ts}_{base}"
    dest = os.path.join(BIN_DIR, new_name)
    try:
        shutil.move(path, dest)
        meta = _load_meta()
        meta["items"].append({
            "name": base,
            "stored_name": new_name,
            "orig_path": os.path.abspath(path),
            "size": os.path.getsize(dest) if os.path.isfile(dest) else 0,
            "time": ts
        })
        _save_meta(meta)
        return True
    except Exception:
        return False

def list_bin_items():
    _ensure_bin()
    meta = _load_meta()
    items = []
    for it in meta.get("items", []):
        p = os.path.join(BIN_DIR, it["stored_name"])
        exists = os.path.exists(p)
        size = os.path.getsize(p) if exists and os.path.isfile(p) else it.get("size", 0)
        items.append({
            **it,
            "path": p,
            "exists": exists,
            "size": size
        })
    return items

def restore_item(stored_name):
    _ensure_bin()
    meta = _load_meta()
    it = next((x for x in meta.get("items", []) if x["stored_name"] == stored_name), None)
    if not it:
        return False
    src = os.path.join(BIN_DIR, stored_name)
    dst_dir = os.path.dirname(it["orig_path"])
    os.makedirs(dst_dir, exist_ok=True)
    try:
        shutil.move(src, it["orig_path"])
        meta["items"] = [x for x in meta["items"] if x["stored_name"] != stored_name]
        _save_meta(meta)
        return True
    except Exception:
        return False

def delete_permanently(stored_name):
    _ensure_bin()
    meta = _load_meta()
    src = os.path.join(BIN_DIR, stored_name)
    try:
        if os.path.isdir(src):
            shutil.rmtree(src, ignore_errors=True)
        else:
            if os.path.exists(src):
                os.remove(src)
        meta["items"] = [x for x in meta["items"] if x["stored_name"] != stored_name]
        _save_meta(meta)
        return True
    except Exception:
        return False
