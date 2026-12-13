#!/usr/bin/env python3
"""PulseChat Pro: bounded FIFO queue, TCP IPC, delivery acknowledgments and events."""
import argparse
import json
import os
import queue
import socket
import threading
import time
import uuid
from datetime import datetime

class Peer:
  def __init__(self, name, sock, pid):
    self.name, self.sock, self.pid = name, sock, pid
    self.send_lock = threading.Lock()

  def send(self, payload):
    data = (json.dumps(payload, ensure_ascii=False) + '\n').encode('utf8')
    with self.send_lock:
      self.sock.sendall(data)

class Broker:
  def __init__(self, capacity=100):
    self.peers = {}
    self.lock = threading.RLock()
    self.messages = queue.Queue(maxsize=capacity)
    self.pending = {}
    self.events = []
    self.event_id = 0
    self.server_pid = os.getpid()
    threading.Thread(target=self.worker, daemon=True, name='message-worker').start()

  def snapshot(self):
    with self.lock:
      return [{'name': p.name, 'pid': p.pid} for p in self.peers.values()]

  def deliver(self, payload, names=None):
    with self.lock:
      dest = [p for n, p in self.peers.items() if names is None or n in names]
    for peer in dest:
      try:
        peer.send(payload)
      except OSError:
        pass

  def event(self, stage, text, message_id=None):
    with self.lock:
      self.event_id += 1
      entry = {'type':'activity', 'id':self.event_id, 'stage':stage,
               'text':text, 'time':datetime.now().strftime('%H:%M:%S'),
               'message_id':message_id}
      self.events.append(entry)
      self.events = self.events[-100:]
    self.deliver(entry)
    print(f'[{entry["time"]}] {stage.upper()}: {text}', flush=True)

  def presence(self):
    self.deliver({'type':'presence', 'users':self.snapshot(), 'server_pid':self.server_pid})

  def worker(self):
    while True:
      record = self.messages.get()
      try:
        sender = record['from']
        recipient = record['to']
        with self.lock:
          recipients = ([n for n in self.peers if n != sender] if recipient == 'Everyone'
                        else ([recipient] if recipient in self.peers and recipient != sender else []))
          self.pending[record['message_id']] = {'sender':sender, 'remaining':set(recipients)}
        if not recipients:
          self.deliver({'type':'delivery', 'message_id':record['message_id'], 'status':'no_recipient'}, [sender])
          self.event('route', f'No online recipient for message from {sender}',record['message_id'])
          with self.lock:
            self.pending.pop(record['message_id'], None)
        else:
          self.deliver({'type':'chat', **record}, recipients)
          self.deliver({'type':'delivery','message_id':record['message_id'], 'status':'sent'}, [sender])
          self.event('route',f'{sender} → {", ".join(recipients)} (TCP delivery)',record['message_id'])
      finally:
        self.messages.task_done()

  def handle(self, conn, addr):
    peer = None
    try:
      with conn, conn.makefile('r', encoding='utf8') as source:
        for raw in source:
          if len(raw) > 12000:
            break
          try:
            obj = json.loads(raw)
          except (ValueError, UnicodeError):
            continue
          if not isinstance(obj,dict):
            continue
          kind = obj.get('type')
          if peer is None:
            if kind != 'join':
              break
            name = obj.get('name')
            pid = obj.get('pid')
            if not isinstance(name,str) or not 1 <= len(name.strip()) <= 24 or not name.strip().replace('_','').replace('-','').isalnum():
              conn.sendall(b'{"type":"error","text":"Use 1-24 letters/numbers for a name"}\n')
              break
            name = name.strip()
            with self.lock:
              if name in self.peers:
                conn.sendall(b'{"type":"error","text":"Name already connected"}\n')
                break
              peer = Peer(name,conn,pid if isinstance(pid,int) and pid > 0 else 0)
              self.peers[name] = peer
            peer.send({'type':'welcome','server_pid':self.server_pid,'name':name})
            self.presence()
            self.event('connect',f'{name} connected (PID {peer.pid})')
          elif kind == 'chat':
            text = obj.get('text')
            dest = obj.get('to','Everyone')
            if not isinstance(text,str) or not 1 <= len(text.strip()) <= 2000:
              peer.send({'type':'error','text':'Message must have 1–2000 characters'})
              continue
            if not isinstance(dest,str) or len(dest) > 24:
              continue
            dest = dest.strip() or 'Everyone'
            message_id = uuid.uuid4().hex[:12]
            record = {'message_id':message_id,'from':peer.name,'to':dest,
                      'text':text.strip(),'time':datetime.now().strftime('%H:%M:%S')}
            with self.lock:
              valid = dest == 'Everyone' or (dest in self.peers and dest != peer.name)
            if not valid:
              peer.send({'type':'error','text':'Recipient is not online'})
              continue
            try:
              self.messages.put_nowait(record)
            except queue.Full:
              peer.send({'type':'error','text':'Message queue is full; try again'})
              self.event('queue','Rejected message: queue full')
              continue
            peer.send({'type':'chat',**record})
            peer.send({'type':'delivery','message_id':message_id,'status':'queued'})
            self.event('queue',f'Message {message_id} queued from {peer.name} (depth {self.messages.qsize()})',message_id)
          elif kind == 'ack':
            message_id = obj.get('message_id')
            if not isinstance(message_id,str):
              continue
            sender = None
            with self.lock:
              item = self.pending.get(message_id)
              if item and peer.name in item['remaining']:
                item['remaining'].remove(peer.name)
                sender = item['sender']
                if not item['remaining']:
                  self.pending.pop(message_id,None)
            if sender:
              self.deliver({'type':'delivery','message_id':message_id,'status':'acknowledged','by':peer.name},[sender])
              self.event('ack',f'{peer.name} acknowledged message {message_id}',message_id)
          elif kind == 'typing':
            dest = obj.get('to','Everyone')
            if not isinstance(dest,str):
              continue
            names = [n for n in self.peers if n != peer.name] if dest == 'Everyone' else [dest]
            self.deliver({'type':'typing','from':peer.name,'to':dest,'active':bool(obj.get('active'))},names)
    except (OSError,UnicodeError):
      pass
    finally:
      if peer:
        with self.lock:
          if self.peers.get(peer.name) is peer:
            del self.peers[peer.name]
        self.presence()
        self.event('disconnect',f'{peer.name} disconnected')

  def serve(self,host,port):
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as sock:
      sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
      sock.bind((host,port))
      sock.listen(32)
      print(f'PulseChat Pro TCP broker | {host}:{port} | PID {self.server_pid}',flush=True)
      while True:
        conn,addr=sock.accept()
        threading.Thread(target=self.handle,args=(conn,addr),daemon=True).start()

if __name__ == '__main__':
  parser=argparse.ArgumentParser()
  parser.add_argument('--host',default='127.0.0.1')
  parser.add_argument('--port',type=int,default=9009)
  parser.add_argument('--queue-size',type=int,default=100)
  args=parser.parse_args()
  Broker(args.queue_size).serve(args.host,args.port)
