# ◉ PulseChat Pro

### Real-Time Linux IPC Chat & Process Monitoring System

**Group 8 · CSE 323 — Operating Systems Design**  
**Faculty:** Dr. Md Mansur ul Mulk [MSLK], Associate Professor, ECE

<p align="left">
  <img src="https://img.shields.io/badge/Platform-WSL%20Ubuntu-E95420?logo=ubuntu&logoColor=white" alt="Platform: WSL Ubuntu" />
  <img src="https://img.shields.io/badge/Language-Python%203-3776AB?logo=python&logoColor=white" alt="Python 3" />
  <img src="https://img.shields.io/badge/Communication-TCP%20Sockets-2563EB" alt="TCP sockets" />
  <img src="https://img.shields.io/badge/Frontend-HTML%20%7C%20CSS%20%7C%20JS-E34F26?logo=html5&logoColor=white" alt="HTML CSS JavaScript" />
  <img src="https://img.shields.io/badge/Dependencies-Python%20Standard%20Library-2E8B57" alt="Python standard library only" />
</p>

PulseChat Pro is a browser-based chat application built to demonstrate **Inter-Process Communication (IPC) in Linux**. Multiple independent Python client processes exchange messages through a central TCP server, while a web dashboard makes the communication flow and Linux process activity visible.

> **The idea:** send a message from Alice, watch it enter a server-side queue, see the broker route it to Bob, and observe Bob's client acknowledge its receipt — all while monitoring the actual Linux processes involved.

---

## ✨ Features

| Feature | What it demonstrates |
|---|---|
| **Real-time group chat** | Multiple client processes exchanging messages through a central broker |
| **Private messaging** | Recipient-based message routing between selected online users |
| **Bounded FIFO message queue** | Thread-safe message buffering and ordered processing |
| **Delivery acknowledgments** | Recipient clients acknowledge message receipt; sender sees delivery progress |
| **IPC event visualizer** | Live connection, queue, routing, acknowledgment and disconnection events |
| **Linux process monitor** | Actual process IDs, sampled CPU usage and resident memory (RSS) from `/proc` |
| **Typing indicator** | Temporary typing events sent through the TCP broker |
| **Browser-based interface** | Chat, connected users and OS monitoring in one dashboard |
| **Multi-user demonstration** | Run Alice, Bob and optional Charlie as separate Linux processes |

## 🧠 Operating Systems Concepts Demonstrated

PulseChat Pro is designed as an Operating Systems project, not simply as a web chat interface.

- **Processes:** the broker and each chat client run as separate Linux processes with their own PIDs.
- **Inter-Process Communication:** client processes exchange newline-delimited JSON messages over TCP sockets.
- **Concurrency:** the broker creates a handler thread for each connected client and uses a separate worker thread to process queued messages.
- **Synchronization:** locks protect shared broker/client state and socket writes; Python's thread-safe `queue.Queue` provides bounded FIFO message buffering.
- **Message coordination:** the broker routes messages and tracks acknowledgments from recipient client processes.
- **Process monitoring:** the dashboard reads Linux `/proc/<pid>/stat` to sample CPU usage and resident memory for the broker and connected clients.
- **Client-server architecture:** each browser communicates with its local Python client over HTTP; Python clients communicate with the broker over TCP.

## 🏗️ System Architecture

```mermaid
flowchart LR
    AUI[ Alice Browser<br/>HTTP :8001 ] <-->|Local HTTP| A[Alice Linux Client]
    BUI[ Bob Browser<br/>HTTP :8002 ] <-->|Local HTTP| B[Bob Linux Client]
    CUI[ Charlie Browser<br/>HTTP :8003 ] <-->|Local HTTP| C[Charlie Linux Client]

    A <-->|TCP socket| S[PulseChat TCP Broker<br/>127.0.0.1:9009]
    B <-->|TCP socket| S
    C <-->|TCP socket| S

    S --- Q[Bounded FIFO Queue]
    S --- W[Message Worker]
    S --- E[IPC Event Log]
```

### How a message travels

1. Alice writes a message in her browser.
2. The browser sends the message to Alice's local Python client through HTTP.
3. Alice's client sends a JSON message to the broker over its TCP socket.
4. The broker validates the message and places it in the bounded FIFO queue.
5. The worker thread takes the message from the queue and routes it to the selected recipient or online group members.
6. The recipient's Python client receives the message and automatically sends an acknowledgment to the broker.
7. The broker updates the sender's delivery status and records the activity in the event timeline.

The same flow works in the opposite direction.

## 🖥️ Dashboard Overview

The browser interface combines three views:

- **Chat workspace:** message history, recipient selector, connected-user list and typing indicator.
- **Live OS monitor:** Linux PIDs, sampled CPU percentage and resident memory (RSS in MB) for the broker and connected clients.
- **IPC event visualizer:** recent connection, queue, routing, acknowledgment and disconnection events.

The dashboard refreshes its state approximately every 700 milliseconds. The first CPU sample can be `0.0%` because CPU usage is calculated from changes between samples.

> **Monitoring note:** the dashboard monitors PulseChat's local Linux processes. It is not a whole-computer CPU/RAM monitor. RSS means resident memory, not total virtual memory.

## 🛠️ Technology Stack

| Technology | Purpose |
|---|---|
| WSL 2 + Ubuntu | Linux environment for running and demonstrating processes |
| Python 3 | TCP broker, client processes, HTTP interface and process sampling |
| `socket` | TCP communication between independent Python processes |
| `threading` | Concurrent client handlers, message worker and client receive loop |
| `queue.Queue` | Bounded, thread-safe FIFO message queue |
| Linux `/proc` | Process CPU-time and resident-memory information |
| HTML | Browser interface structure |
| CSS | Dashboard styling and responsive layout |
| JavaScript | Chat interaction, state polling and live interface updates |

**Dependencies:** Python standard library only. No `pip install` is required.

## 🚀 Getting Started — WSL Ubuntu

### Requirements

- Windows with WSL 2 and an Ubuntu distribution
- Python 3
- A modern web browser
- `unzip` (only needed to extract the downloaded ZIP from Ubuntu)

Check Python:

```bash
python3 --version
```

### 1. Extract the project

If `PulseChat_Pro_Group8.zip` is in your Windows Downloads folder:

```bash
cd ~
unzip /mnt/c/Users/USER/Downloads/PulseChat_Pro_Group8.zip
cd ~/PulseChat_Pro_Group8
ls
```

If `unzip` is not installed:

```bash
sudo apt update
sudo apt install unzip -y
```

If you extracted the ZIP using Windows File Explorer, simply `cd` into the extracted `PulseChat_Pro_Group8` directory that contains `server.py`.

### 2. Start the broker — Terminal 1

Open the first Ubuntu terminal:

```bash
cd ~/PulseChat_Pro_Group8
python3 server.py
```

The broker listens on `127.0.0.1:9009` by default and uses a bounded queue with a default capacity of 100 messages.

### 3. Start Alice — Terminal 2

Open a second Ubuntu terminal:

```bash
cd ~/PulseChat_Pro_Group8
python3 client.py --name Alice --web-port 8001
```

### 4. Start Bob — Terminal 3

Open a third Ubuntu terminal:

```bash
cd ~/PulseChat_Pro_Group8
python3 client.py --name Bob --web-port 8002
```

### 5. Open the chat interfaces

| User | Browser address |
|---|---|
| Alice | [http://localhost:8001](http://localhost:8001) |
| Bob | [http://localhost:8002](http://localhost:8002) |

Keep the server and client terminals running while using the application.

### 6. Add Charlie (optional) — Terminal 4

To demonstrate three independent client processes and private messaging:

```bash
cd ~/PulseChat_Pro_Group8
python3 client.py --name Charlie --web-port 8003
```

Open [http://localhost:8003](http://localhost:8003). In Alice's **Send to** selector, choose Charlie and send a private message. Charlie should receive it; Bob should not.

## 🎬 Recommended Live Demonstration

A short demonstration can show the key OS concepts in this order:

1. Start the broker, Alice and Bob in three separate Ubuntu terminals.
2. Open both browser interfaces and show the connected-user list.
3. Send a group message from Alice to Bob; show the queue, route and acknowledgment events.
4. Reply from Bob to Alice to demonstrate bidirectional communication.
5. Start Charlie and send a private message to Charlie; confirm Bob does not receive it.
6. Type in one chat window and show the temporary typing indicator in the recipient's window.
7. Show the process monitor and compare its PIDs with the Linux process list:

   ```bash
   ps -ef | grep '[p]ython3'
   ```

8. Stop one client with `Ctrl+C` and show its disconnection event. Restart it to demonstrate reconnection.

## 🧪 Run the Integration Test

From the project directory:

```bash
python3 tests/test_end_to_end.py
```

The integration test starts real broker and client subprocesses on temporary local ports. It checks:

- Two-client group messaging
- Recipient acknowledgment
- `/proc` process monitoring data availability
- IPC event timeline activity
- Third-client private routing (the non-recipient does not receive the private message)
- Bidirectional messaging

Expected successful output includes:

```text
PASS: two clients + group messaging + recipient ACK + /proc monitor + event timeline
PASS: third client + private routing (Bob does not see Charlie DM)
PASS: bidirectional messaging
```

## 📁 Project Structure

```text
PulseChat_Pro_Group8/
├── server.py                 # TCP broker, client handlers, FIFO queue and ACK tracking
├── client.py                 # Per-user TCP client, local HTTP server and /proc monitor
├── static/
│   └── index.html            # Chat UI, monitoring dashboard and event visualizer
├── tests/
│   └── test_end_to_end.py    # Integration smoke test
├── README.md                 # Project documentation
├── QUICK_START.txt           # Short WSL startup guide
└── .gitignore
```

## ⚙️ Default Ports

| Port | Service | Default binding |
|---|---|---|
| `9009` | TCP message broker | `127.0.0.1` |
| `8001` | Alice's local web interface | `127.0.0.1` |
| `8002` | Bob's local web interface | `127.0.0.1` |
| `8003` | Charlie's local web interface (optional) | `127.0.0.1` |

The broker port can be changed with `--port`; its queue capacity can be changed with `--queue-size`. Client broker connection settings can be changed with `--broker-host` and `--broker-port`.

## ⚠️ Design Scope & Limitations

PulseChat Pro is an **educational local IPC demonstration**, not a production-ready or secure public messaging service.

- The broker queue and message state are held in memory; messages are not persisted after a restart.
- An acknowledgment means the recipient's **client process received the message and acknowledged it**. It does not prove that a person opened or read the message.
- The application does not currently provide user authentication, TLS, end-to-end encryption or encrypted message storage.
- The broker and web interfaces bind to loopback (`127.0.0.1`) by default for local use.
- CPU readings are sampled; the first sample may be zero, and values can vary with polling intervals and system load.
- The process monitor reports CPU and RSS for PulseChat's broker and connected client processes, not total machine resource usage.
- The queue-events tile counts queue events retained in the client's recent activity window; it is not a live queue-depth meter. Queue depth at enqueue time is included in the broker's queue event text.

## 👥 Group 8 — Project Team

**Course:** CSE 323 — Operating Systems Design  
**Faculty:** Dr. Md Mansur ul Mulk [MSLK], Associate Professor, ECE

| Student | ID | Contribution areas |
|---|---|---|
| **Arafat Zaman Ratul** | `2311539042` | IPC architecture, TCP broker, queue and acknowledgment logic, process-monitoring integration |
| **Md. Al-Amin** | `2131585642` | Browser interface, client-side interactions, live indicators, testing and demonstration |

*Update the contribution descriptions if the division of work changes before submission.*

---

## 📌 Project Summary

PulseChat Pro brings together **Linux processes, TCP socket communication, concurrency, synchronized message queuing, delivery acknowledgments and `/proc`-based monitoring** in one demonstrable application. The browser dashboard makes these Operating Systems concepts visible, while the Python backend performs the actual communication between independent Linux processes.

**Built for learning. Designed to demonstrate how Linux processes communicate.**
