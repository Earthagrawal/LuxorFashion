"""
run_all.py — Start all agents and MCP server
──────────────────────────────────────────────
Launches MA (8002), MPP (8003), SA (8001), and MCP (8000) as subprocesses.
Press Ctrl+C to stop all.
"""

import os
import signal
import subprocess
import sys
import time

# Scripts is in scripts/, so root is one level up
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")

# We need to set PYTHONPATH so that `import utils` and `import Connectors` work,
# AND we run the modules from src.
env = os.environ.copy()
env["PYTHONPATH"] = f"{PROJECT_ROOT}{os.pathsep}{env.get('PYTHONPATH', '')}"
# Log messages contain emoji/arrows; force UTF-8 so Windows consoles (cp1252) don't raise UnicodeEncodeError.
env.setdefault("PYTHONUTF8", "1")
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

SERVERS = [
    {
        "name": "Merchant Agent (MA)",
        "port": 8002,
        "cmd": [sys.executable, "-m", "merchant_agent.server"],
    },
    {
        "name": "Payment Processor (MPP)",
        "port": 8003,
        "cmd": [sys.executable, "-m", "payment_processor.server"],
    },
    {
        "name": "Shopping Agent (SA)",
        "port": 8001,
        "cmd": [sys.executable, "-m", "shopping_agent.server"],
    },
    {
        "name": "MCP Server",
        "port": 8000,
        "cmd": [sys.executable, "-m", "mcp_server.server"],
    },
]


def main():
    processes = []

    def shutdown(signum=None, frame=None):
        print("\n Shutting down all servers...")
        for name, proc in processes:
            if proc.poll() is None:
                print(f"   Stopping {name}...")
                proc.terminate()
        for name, proc in processes:
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        print(" All servers stopped.")
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    print("=" * 60)
    print(" Agent Commerce — Starting All Servers")
    print("=" * 60)

    for server in SERVERS:
        print(f"\n Starting {server['name']} on port {server['port']}...")
        proc = subprocess.Popen(
            server["cmd"],
            cwd=SRC_DIR,
            env=env,
        )
        processes.append((server["name"], proc))
        # Give each server a moment to start
        time.sleep(2)

        if proc.poll() is not None:
            print(f" {server['name']} failed to start!")
            shutdown()
        else:
            print(f" {server['name']} started (PID: {proc.pid})")

    print("\n" + "=" * 60)
    print(" All servers running!")
    print("=" * 60)
    print(f"\n   MA  → http://localhost:8002")
    print(f"   MPP → http://localhost:8003")
    print(f"   SA  → http://localhost:8001")
    print(f"   MCP → http://localhost:8000 (MCP: http://localhost:8000/mcp)")
    print(f"\n   Press Ctrl+C to stop all servers\n")

    # Stream output from all processes
    try:
        while True:
            for name, proc in processes:
                if proc.poll() is not None:
                    print(f"\n  {name} exited with code {proc.returncode}")
            time.sleep(1)
    except KeyboardInterrupt:
        shutdown()


if __name__ == "__main__":
    main()
