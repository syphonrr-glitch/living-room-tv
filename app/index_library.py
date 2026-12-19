"""Run indexing outside the UI. Local features and markers stay under ROOM_DATA."""
import os
import sys
from collections import defaultdict
from media_index import DATA, refresh, runtime, scan
from detector import analyse


def main():
    os.umask(0o077)
    if hasattr(os,"nice"):os.nice(12)
    os.environ.update(runtime())
    files=scan()
    if not files:return
    if "--local-only" not in sys.argv:
        refresh("--refresh" in sys.argv)
    groups=defaultdict(list)
    for (series,season,episode),path in sorted(files.items()):
        if season and series!="videos":groups[series,season].append(path)
    print("Finding openings and credits",flush=True)
    analyse(list(groups.values()),DATA/"analysis")
    print("Complete",flush=True)


if __name__=="__main__":
    main()
