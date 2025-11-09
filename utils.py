import os
import time

def human_readable_size(num, suffix="B"):
    if num is None:
        return "0 B"
    for unit in ["", "K", "M", "G", "T", "P", "E", "Z"]:
        if abs(num) < 1024.0:
            return f"{num:3.1f} {unit}{suffix}"
        num /= 1024.0
    return f"{num:.1f} Y{suffix}"

def list_dir_recursive(path, include_dirs=True):
    """Yield dicts for files/dirs."""
    for root, dirs, files in os.walk(path):
        if include_dirs:
            for d in dirs:
                p = os.path.join(root, d)
                try:
                    st = os.stat(p)
                    yield {
                        "Name": d,
                        "Path": p,
                        "Type": "Folder",
                        "Size": 0,
                        "Created": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_ctime)),
                        "Modified": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime)),
                        "Extension": "",
                    }
                except Exception:
                    pass
        for f in files:
            p = os.path.join(root, f)
            try:
                st = os.stat(p)
                ext = os.path.splitext(f)[1].lstrip(".").lower()
                yield {
                    "Name": f,
                    "Path": p,
                    "Type": "File",
                    "Size": st.st_size,
                    "Created": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_ctime)),
                    "Modified": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime)),
                    "Extension": ext,
                }
            except Exception:
                pass

def top_n_dirs_by_size(path, n=10):
    """Compute folder sizes (non-recursive sum of subtree)."""
    sizes = {}
    for root, dirs, files in os.walk(path):
        total = 0
        for f in files:
            fp = os.path.join(root, f)
            try:
                total += os.path.getsize(fp)
            except Exception:
                pass
        sizes[root] = total
    pairs = sorted(sizes.items(), key=lambda x: x[1], reverse=True)[:n]
    return pairs
