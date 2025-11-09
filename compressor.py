import os
import shutil
import zipfile
import tarfile

def compress_to_zip(source_path, dest_zip_path):
    source_path = os.path.abspath(source_path)
    base_dir = os.path.dirname(source_path)
    root_name = os.path.basename(source_path)
    with zipfile.ZipFile(dest_zip_path, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        if os.path.isdir(source_path):
            for root, dirs, files in os.walk(source_path):
                for f in files:
                    fp = os.path.join(root, f)
                    arc = os.path.relpath(fp, start=base_dir)
                    zf.write(fp, arc)
        else:
            zf.write(source_path, root_name)

def extract_zip(zip_path, dest_dir):
    with zipfile.ZipFile(zip_path, 'r') as zf:
        zf.extractall(dest_dir)

def compress_to_tar(source_path, dest_tar_path, mode="w:gz"):
    with tarfile.open(dest_tar_path, mode) as tf:
        tf.add(source_path, arcname=os.path.basename(source_path))

def extract_tar(tar_path, dest_dir):
    with tarfile.open(tar_path, 'r:*') as tf:
        tf.extractall(dest_dir)

def make_archive(source_path, archive_path_no_ext, format="zip"):
    # format: "zip", "gztar", "tar", "bztar", "xztar"
    shutil.make_archive(archive_path_no_ext, format, root_dir=os.path.dirname(source_path),
                        base_dir=os.path.basename(source_path))
