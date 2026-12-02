"""Download only the needed tiles of the City of Melbourne 2018 3D point cloud (4.3 GB zip) using HTTP range requests.

Usage: python3 analysis/download_pointcloud_tiles.py <tiles_needed_csv> <out_dir>
Resumable: tiles already on disk with the right size are skipped.
"""
import os
import sys
import time

import pandas as pd
from remotezip import RemoteZip

URL = "https://opendatasoft-s3.s3.ap-southeast-2.amazonaws.com/attachments/CoM_Point_Cloud_2018_LAS.zip"
need, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
names = set(pd.read_csv(need).name)
for attempt in range(10):
    try:
        with RemoteZip(URL) as z:
            todo = [i for i in z.infolist() if os.path.basename(i.filename)[:-4] in names
                    and not (os.path.exists(f"{out}/{os.path.basename(i.filename)}")
                             and os.path.getsize(f"{out}/{os.path.basename(i.filename)}") == i.file_size)]
            print(f"{len(todo)} tiles to fetch", flush=True)
            for i in todo:
                data = z.read(i)
                with open(f"{out}/{os.path.basename(i.filename)}", "wb") as fh:
                    fh.write(data)
                print("ok", i.filename, flush=True)
        break
    except Exception as ex:
        print("retry", attempt, ex, flush=True)
        time.sleep(30)
print("done", flush=True)
