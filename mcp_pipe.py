import asyncio
import json
import logging
import os
import random
import signal
import subprocess
import sys
import threading
import websockets
from http.server import HTTPServer, BaseHTTPRequestHandler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("MCP_PIPE")

INITIAL_BACKOFF = 1
MAX_BACKOFF = 60


class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"OK")

    def log_message(self, format, *args):
        pass


def start_health_server():
    port = int(os.environ.get("PORT", 10000))
    server = HTTPServer(("0.0.0.0", port), HealthHandler)
    server.serve_forever()


async def pipe_websocket_to_process(websocket, process):
    try:
        while True:
            message = await websocket.recv()
            logger.info(f"<< {message[:120]}...")
            if isinstance(message, bytes):
                message = message.decode("utf-8")
            process.stdin.write(message + "\n")
            process.stdin.flush()
    except Exception as e:
        logger.error(f"WebSocket read error: {e}")
        raise


async def pipe_process_to_websocket(process, websocket):
    loop = asyncio.get_event_loop()
    try:
        while True:
            data = await loop.run_in_executor(None, process.stdout.readline)
            if not data:
                logger.info("MCP subprocess stdout closed")
                break
            logger.info(f">> {data[:120]}...")
            await websocket.send(data)
    except Exception as e:
        logger.error(f"Process read error: {e}")
        raise


async def connect_to_server(uri, target_script):
    backoff = INITIAL_BACKOFF
    while True:
        process = None
        try:
            logger.info("Connecting to Xiaozhi MCP endpoint...")
            async with websockets.connect(uri, ping_interval=20, ping_timeout=20) as websocket:
                logger.info("Successfully connected to Xiaozhi MCP server!")
                backoff = INITIAL_BACKOFF

                process = subprocess.Popen(
                    [sys.executable, target_script],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=sys.stderr,
                    text=True,
                    bufsize=1,
                )

                await asyncio.gather(
                    pipe_websocket_to_process(websocket, process),
                    pipe_process_to_websocket(process, websocket),
                )
        except Exception as e:
            logger.error(f"Connection interrupted: {e}")
        finally:
            if process and process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()

        wait_time = backoff + random.uniform(0, 1)
        logger.info(f"Reconnecting in {wait_time:.1f}s...")
        await asyncio.sleep(wait_time)
        backoff = min(backoff * 2, MAX_BACKOFF)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python3 mcp_pipe.py <mcp_script.py>")
        sys.exit(1)

    endpoint_url = os.environ.get("MCP_ENDPOINT")
    if not endpoint_url:
        logger.error("MCP_ENDPOINT environment variable is not set!")
        sys.exit(1)

    # Keep Render web service health check happy on PORT
    threading.Thread(target=start_health_server, daemon=True).start()

    target = sys.argv[1]
    signal.signal(signal.SIGINT, lambda s, f: sys.exit(0))
    asyncio.run(connect_to_server(endpoint_url, target))
