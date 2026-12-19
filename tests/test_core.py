import sys
import os
import json
import tempfile
from pathlib import Path
import urllib.request as url
import urllib.error
import unittest
from unittest.mock import patch
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
from cues import Prompts,identity
from detector import align,normalise,chapter_prior
from media_index import scan,build
from remote import Remote,cec_event
from transport import Transport


class MarkerTests(unittest.TestCase):
    def test_cold_open(self):
        rng=np.random.default_rng(41)
        a=rng.normal(size=(1750,35))
        b=rng.normal(size=(1660,35))
        b[650:910]=a[260:520]+rng.normal(scale=.15,size=(260,35))
        _,start,end,other,_=align(normalise(a),normalise(b))
        self.assertAlmostEqual(start,65,delta=2)
        self.assertAlmostEqual(end,130,delta=2)
        self.assertAlmostEqual(other,162.5,delta=2)
        self.assertIsNone(align(normalise(a),normalise(rng.normal(size=a.shape))))

    def test_named_chapters(self):
        m=chapter_prior([(123,159,"Intro"),(1180,1200,"End Credits")],1200)
        self.assertEqual(m,{"intro":[123,159],"credits":1180})
        self.assertEqual(chapter_prior([(0,1200,"Credits")],1200),{})

    def test_prompts(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"Episode.mp4"
            p.write_bytes(b"demo")
            cues=Prompts(p,Path(folder))
            cues.path.write_text(json.dumps({"intro":[12,49],"credits":405}))
            self.assertFalse(cues.at(11,430,True))
            self.assertEqual(cues.at(12,430,True)[2],49)
            self.assertFalse(cues.at(50,430,True))
            self.assertFalse(cues.at(410,430,False))
            self.assertEqual(cues.at(410,430,True)[0],"next")
            cues.dismissed.add("next")
            self.assertFalse(cues.at(410,430,True))
            p.write_bytes(b"new edition")
            self.assertNotEqual(cues.path.stem,identity(p))

    def test_library(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for n in ("Example S01E10.mp4","Example S01E02.mkv","Something.mp4","unrelated.txt"):
                (root/n).write_bytes(b"example")
            shows=build(scan(root),root)
            rows=next(s["episodes"] for s in shows if s["name"]=="Example")
            self.assertEqual([r["ep"] for r in rows],[2,10])
            self.assertEqual(sum(len(s["episodes"]) for s in shows),3)


class ActionTests(unittest.TestCase):
    def test_host_actions(self):
        from commands import valid_action
        for action in ("room:pick:12","room:name:My TV","ym:play:sp-2-7",
                       "ym:restart:local1234567890aaaa-12-123","media","recent-0"):
            self.assertTrue(valid_action(action),action)
        for action in ("https://invalid.example","room:pick:../1","room:name:bad\ninput",
                       "ym:play:../file","recent-6","shell","room:index:arbitrary",None):
            self.assertFalse(valid_action(action),action)


class RemoteTests(unittest.TestCase):
    def test_cec(self):
        self.assertEqual(cec_event("TRAFFIC key pressed: up (1)"),"up")
        self.assertIsNone(cec_event("key released: up (1)"))

    @patch.dict(os.environ,ROOM_REMOTE_IP="127.0.0.1")
    def test_pairing(self):
        keys=[]
        r=Remote(keys.append)
        self.assertFalse(r.server)
        r.toggle()
        try:
            def post(data,origin=None):
                req=url.Request(r.url+"/key",json.dumps(data).encode(),{"Origin":origin or r.url,"Content-Type":"application/json"})
                try:
                    with url.urlopen(req,timeout=2) as response:
                        return response.status,json.loads(response.read())
                except urllib.error.HTTPError as e:
                    e.close()
                    return e.code,{}
            with url.urlopen(r.url,timeout=2) as page:
                self.assertIn(b"Pair phone",page.read())
            self.assertEqual(post({"key":"select"})[0],403)
            pin=r.pin
            self.assertEqual(post({"pin":pin},"http://localhost")[0],403)
            token=post({"pin":pin})[1]["token"]
            self.assertEqual(post({"pin":pin})[0],403)
            self.assertEqual(post({"key":"shell","token":token})[0],400)
            self.assertEqual(post({"key":"play","token":token})[0],200)
            self.assertEqual(keys,["play"])
            r.expires=0
            self.assertEqual(post({"key":"play","token":token})[0],403)
        finally:r.stop()
        self.assertIsNone(r.token)


if __name__=="__main__":
    unittest.main()
