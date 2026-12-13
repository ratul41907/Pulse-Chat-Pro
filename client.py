#!/usr/bin/env python3
"""Per-user Linux process: TCP client + loopback HTTP interface + /proc monitor."""
import argparse
from collections import deque
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
import os
from pathlib import Path
import socket
import threading
import time
from urllib.parse import urlparse

class CpuMeter:
  def __init__(self):
    self.previous={}
    self.hz=os.sysconf('SC_CLK_TCK')
    self.page=os.sysconf('SC_PAGE_SIZE')

  def sample(self,pid):
    if not pid or not isinstance(pid,int):
      return None
    try:
      stat=Path(f'/proc/{pid}/stat').read_text()
      rest=stat[stat.rfind(')')+2:].split()
      ticks=int(rest[11])+int(rest[12]) # utime/stime fields 14 and 15
      rss_pages=int(rest[21]) # field 24
      now=time.monotonic()
      before=self.previous.get(pid)
      self.previous[pid]=(ticks,now)
      cpu=max(0,100*(ticks-before[0])/self.hz/(now-before[1])) if before and now>before[1] else 0
      return {'pid':pid,'cpu_pct':round(cpu,1),'ram_mb':round(rss_pages*self.page/1048576,1)}
    except (FileNotFoundError,PermissionError,ValueError,IndexError,OSError):
      return None

class ChatNode:
  def __init__(self,name,host,port):
    self.name=name
    self.events=deque(maxlen=250)
    self.activity=deque(maxlen=120)
    self.delivery={}
    self.typing={}
    self.online=[]
    self.counter=0
    self.error=None
    self.server_pid=None
    self.lock=threading.RLock()
    self.send_lock=threading.Lock()
    self.meter=CpuMeter()
    self.sock=socket.create_connection((host,port),timeout=5)
    self.sock.settimeout(None)
    self.send_tcp({'type':'join','name':name,'pid':os.getpid()})
    threading.Thread(target=self.receive,daemon=True).start()

  def send_tcp(self,obj):
    if self.error:
      raise RuntimeError(self.error)
    with self.send_lock:
      self.sock.sendall((json.dumps(obj,ensure_ascii=False)+'\n').encode('utf8'))

  def receive(self):
    try:
      with self.sock.makefile('r',encoding='utf8') as reader:
        for raw in reader:
          data=json.loads(raw)
          kind=data.get('type')
          if kind=='chat':
            with self.lock:
              self.counter+=1
              data['id']=self.counter
              self.events.append(data)
              self.delivery.setdefault(data['message_id'],'received' if data['from']!=self.name else 'queued')
            if data['from']!=self.name:
              self.send_tcp({'type':'ack','message_id':data['message_id']})
          elif kind=='delivery':
            with self.lock:
              current=self.delivery.get(data['message_id'])
              order={'queued':0,'sent':1,'acknowledged':2,'no_recipient':2,'received':2}
              if order.get(data['status'],0)>=order.get(current,-1):
                self.delivery[data['message_id']]=data['status']
          elif kind=='activity':
            with self.lock:
              self.activity.append(data)
          elif kind=='presence':
            with self.lock:
              self.online=data.get('users',[])
              self.server_pid=data.get('server_pid')
          elif kind=='welcome':
            with self.lock:
              self.server_pid=data.get('server_pid')
          elif kind=='typing':
            with self.lock:
              self.typing[data.get('from','')]=(bool(data.get('active')),data.get('to','Everyone'),time.monotonic())
          elif kind=='error':
            with self.lock:
              self.activity.append({'id':time.time_ns(),'stage':'warning','text':data.get('text','Error'), 'time':time.strftime('%H:%M:%S')})
    except (OSError,ValueError,RuntimeError):
      pass
    finally:
      with self.lock:
        self.error=self.error or 'Disconnected from TCP broker'

  def state(self):
    with self.lock:
      online=list(self.online)
      pid=self.server_pid
      typing=[name for name,(active,to,when) in self.typing.items() if active and time.monotonic()-when<3 and (to in ('Everyone',self.name))]
      events=list(self.events)
      delivery=dict(self.delivery)
      activity=list(self.activity)
      error=self.error
    monitoring=[]
    for item in [{'name':'TCP Broker','pid':pid}]+online:
      values=self.meter.sample(item.get('pid'))
      monitoring.append({'name':item['name'],**(values or {'pid':item.get('pid'), 'cpu_pct':None,'ram_mb':None})})
    return {'name':self.name,'pid':os.getpid(),'server_pid':pid,'online':online,'events':events,
            'delivery':delivery,'activity':activity,'queue_events':sum(1 for e in activity if e['stage']=='queue'),
            'typing':typing,'monitoring':monitoring,'error':error}

def handler_factory(node):
  html=Path(__file__).resolve().parent/'static'/'index.html'
  class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
      return
    def json_response(self,status,obj):
      body=json.dumps(obj,ensure_ascii=False).encode('utf8')
      self.send_response(status)
      self.send_header('Content-Type','application/json; charset=utf-8')
      self.send_header('Content-Length',str(len(body)))
      self.send_header('Cache-Control','no-store')
      self.end_headers()
      self.wfile.write(body)
    def do_GET(self):
      path=urlparse(self.path).path
      if path=='/':
        data=html.read_bytes()
        self.send_response(200)
        self.send_header('Content-Type','text/html; charset=utf-8')
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        self.wfile.write(data)
      elif path=='/api/state':
        self.json_response(200,node.state())
      else:
        self.send_error(404)
    def do_POST(self):
      path=urlparse(self.path).path
      try:
        size=int(self.headers.get('Content-Length','0'))
        if not 0 < size <= 6000:
          raise ValueError('Invalid request size')
        data=json.loads(self.rfile.read(size))
        if path=='/api/send':
          message=data.get('text')
          recipient=data.get('to','Everyone')
          if not isinstance(message,str) or not 1<=len(message.strip())<=2000:
            raise ValueError('Message must have 1–2000 characters')
          if not isinstance(recipient,str) or len(recipient)>24:
            raise ValueError('Invalid recipient')
          node.send_tcp({'type':'chat','text':message.strip(),'to':recipient})
        elif path=='/api/typing':
          node.send_tcp({'type':'typing','active':bool(data.get('active')),'to':str(data.get('to','Everyone'))})
        else:
          return self.send_error(404)
        self.json_response(200,{'ok':True})
      except (ValueError,RuntimeError,OSError) as error:
        self.json_response(400,{'error':str(error)})
  return Handler

if __name__=='__main__':
  parser=argparse.ArgumentParser()
  parser.add_argument('--name',required=True)
  parser.add_argument('--web-port',type=int,required=True)
  parser.add_argument('--broker-host',default='127.0.0.1')
  parser.add_argument('--broker-port',type=int,default=9009)
  args=parser.parse_args()
  node=ChatNode(args.name,args.broker_host,args.broker_port)
  with ThreadingHTTPServer(('127.0.0.1',args.web_port),handler_factory(node)) as http:
    print(f'PulseChat Pro | {args.name} | Linux PID {os.getpid()} | http://localhost:{args.web_port}',flush=True)
    try:
      http.serve_forever()
    finally:
      node.sock.close()
