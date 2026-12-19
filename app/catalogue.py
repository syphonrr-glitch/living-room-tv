"""Catalogue navigation, watch history and autoplay shared by both hosts."""
import json
from media_index import atomic,uid

class Catalogue:
    def present(self, version, files, shows, resume=None, paused=False):
        if version != self.version:
            return False
        self.files = {uid(key): path for key,path in files.items()}
        self.shows = shows
        self.items = {}
        for show in shows:
            for group in (True,False):
                rows = [r for r in show["episodes"] if bool(r["season"]) == group]
                for i, row in enumerate(rows):
                    row["next"] = rows[i+1]["id"] if i+1 < len(rows) else None
                    row["prev"] = rows[i-1]["id"] if i else None
                    row["show"] = show["key"]
                    self.items[row["id"]] = row
        self.tv.js("YourMedia.open("+json.dumps(shows)+","+json.dumps(self.state)+")")
        if resume in self.items and not self.process:
            self.start(resume,paused=paused)
        return False

    def persist(self):
        try:
            atomic(self.state_file,json.dumps(self.state).encode())
        except OSError:
            self.error = "Could not save playback progress."

    def action(self, action):
        if action == "media":
            self.browse()
        elif action == "ym:exit":
            self.version += 1
            self.files.clear()
            self.tv.js("YourMedia.exit()")
        elif action == "ym:auto":
            self.state["autoplay"] = not self.state["autoplay"]
            self.persist()
            self.tv.js("YourMedia.saved("+json.dumps(self.state)+")")
        elif action.startswith(("ym:play:","ym:restart:")) and not self.process:
            _,mode,key = action.split(":",2)
            if key in self.files and key in self.items:
                self.start(key, mode == "restart")
