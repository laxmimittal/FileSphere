import os
import hashlib
from collections import defaultdict

def _chunk_reader(fobj, chunk_size=8192):
    while True:
        chunk = fobj.read(chunk_size)
        if not chunk:
            break
        yield chunk

def file_hash(path, progress=None):
    h = hashlib.sha256()
    try:
        total = os.path.getsize(path)
        done = 0
        with open(path, "rb") as f:
            for ch in _chunk_reader(f, 1024 * 256):
                h.update(ch)
                done += len(ch)
                if progress and total:
                    progress(min(int(done / total * 100), 100))
    except Exception:
        return None
    return h.hexdigest()

def analyze_files(files, compute_hashes_for_duplicates=True, progress_callback=None):
    """
    files: list of file dicts {Path, Size, Extension, ...}
    """
    total = len(files)
    sizes_by_name = defaultdict(int)
    duplicate_groups = []

    # Hash-based dup detection
    hash_map = defaultdict(list)

    for i, f in enumerate(files, start=1):
        p = f["Path"]
        if f["Type"].lower() == "file":
            sizes_by_name[p] += f.get("Size", 0)
            if compute_hashes_for_duplicates:
                if progress_callback:
                    progress_callback(int((i-1)/total*100), f"Hashing {os.path.basename(p)}")
                h = file_hash(p)
                if h:
                    hash_map[h].append((p, f.get("Size", 0)))
        if progress_callback:
            progress_callback(int(i/total*100), "Scanning...")

    for h, items in hash_map.items():
        if len(items) > 1:
            sz = items[0][1] if items else 0
            duplicate_groups.append({
                "hash": h,
                "size": sz,
                "paths": [p for p, _ in items]
            })

    total_size = sum(f.get("Size", 0) for f in files if f["Type"].lower() == "file")
    return {
        "total_size": total_size,
        "file_sizes": sizes_by_name,  # path -> size
        "duplicate_groups": duplicate_groups
    }
