"""Opt-in LAN remote with one paired client. All commands pass through an allowlist."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
import ipaddress
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import threading
import time

ACTIONS=frozenset("up down left right select back home play prev next louder quieter skip subs".split())
CEC={"select":"select","enter":"select","exit":"back","return":"back","back":"back","play":"play",
    "pause":"play","stop":"back","forward":"next","backward":"prev","fast forward":"right",
    "rewind":"left","volume up":"louder","volume down":"quieter","root menu":"home",
    **{direction:direction for direction in ("up","down","left","right")}}


def local_ip():
    override=os.environ.get("ROOM_REMOTE_IP")
    if override:
        addr=ipaddress.IPv4Address(override)
    else:
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
            # Query the OS routing table. UDP connect sends no application data.
            s.connect(("192.0.2.1",9))
            addr=ipaddress.ip_address(s.getsockname()[0])
    if not any(addr in ipaddress.ip_network(block) for block in
               ("192.168.0.0/16","172.16.0.0/12","10.0.0.0/8","127.0.0.0/8","100.64.0.0/10")):
        raise ValueError("Select a private interface")
    return str(addr)


class Remote:
    def __init__(self,dispatch):
        self.dispatch=dispatch
        self.server=None
        self.access=threading.Lock()
        self.status={}
        self.token=self.pin=None
        self.expires=0

    def toggle(self):
        if self.server:
            self.stop()
            return
        with self.access:
            self.token=None
            self.pin=f"{secrets.randbelow(100000000):08d}"
            self.attempts=0
            self.expires=time.monotonic()+180
        server=ThreadingHTTPServer((local_ip(),0),Handler)
        self.url="http://%s:%d"%server.server_address
        server.remote=self
        self.server=server
        threading.Thread(target=server.serve_forever,daemon=True,kwargs={"poll_interval":.12}).start()

    def stop(self):
        server,self.server=self.server,None
        with self.access:
            self.token=self.pin=None
        if server:
            server.shutdown()
            server.server_close()

    def label(self):
        if not self.server:return ""
        if time.monotonic()>self.expires:
            self.stop()
            return ""
        if self.token:return "Phone paired · Stop remote to disconnect"
        return f"{self.url}   ·   PIN {self.pin}"

    def handle(self,server,packet):
        with self.access:
            if server is not self.server or time.monotonic()>self.expires:return 403,{}
            if "pin" in packet:
                pin=packet["pin"]
                if not self.pin or self.attempts>=6:return 403,{}
                self.attempts+=1
                if not isinstance(pin,str) or not pin.isascii() or not secrets.compare_digest(pin,self.pin):
                    return 403,{}
                self.pin=None
                self.token=secrets.token_urlsafe(32)
                self.expires=time.monotonic()+4*3600
                return 200,dict(token=self.token)
            token=packet.get("token")
            if not self.token or not isinstance(token,str) or not token.isascii() or not secrets.compare_digest(self.token,token):
                return 403,{}
            action=packet.get("key","")
            if action=="status":return 200,self.status
            if not isinstance(action,str) or action not in ACTIONS:return 400,{}
            self.dispatch(action)
            return 200,{"ok":True}


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def setup(self):
        super().setup()
        self.connection.settimeout(4)

    def reply(self,status,data,mime="application/json"):
        if isinstance(data,dict):data=json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path!="/" or "http://"+self.headers.get("Host","")!=self.server.remote.url:
            return self.reply(404,{})
        self.reply(200,Path(__file__).with_name("remote.html").read_bytes(),"text/html; charset=utf-8")

    def do_POST(self):
        remote=self.server.remote
        if (self.path!="/key" or self.headers.get("Origin")!=remote.url or
            "http://"+self.headers.get("Host","")!=remote.url or
            self.headers.get_content_type()!="application/json"):
            return self.reply(403,{})
        try:
            length=int(self.headers.get("Content-Length","0"))
            if not 0<length<=512:raise ValueError()
            packet=json.loads(self.rfile.read(length))
            if not isinstance(packet,dict):raise ValueError()
        except (ValueError,RecursionError):
            return self.reply(400,{})
        self.reply(*remote.handle(self.server,packet))


def cec_event(line):
    m=re.search(r"key pressed:\s*([a-z ]+)",line.lower())
    return CEC.get(m[1].strip()) if m else None


class CECReader:
    def __init__(self,dispatch):
        self.proc=subprocess.Popen(["cec-client","-d","8"],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,text=True,errors="replace")
        def consume():
            for line in self.proc.stdout:
                action=cec_event(line)
                if action:dispatch(action)
        threading.Thread(target=consume,daemon=True).start()

    def stop(self):
        if self.proc.poll() is None:self.proc.terminate()
