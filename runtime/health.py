"""Minimal HTTP health server for Docker/K8s probes."""
import anyio
import json


async def health_server(host: str = "0.0.0.0", port: int = 8080):
    """Exposes /health and /ready endpoints."""
    async def handle(client):
        async with client:
            try:
                request = await client.receive(4096)
                path = request.decode().split(" ")[1].split("?")[0] if request else "/"
                if path in ("/health", "/ready"):
                    body = json.dumps({"status": "ok"}).encode()
                    response = (
                        b"HTTP/1.1 200 OK\r\n"
                        b"Content-Type: application/json\r\n"
                        b"Content-Length: " + str(len(body)).encode() + b"\r\n\r\n"
                        + body
                    )
                else:
                    response = b"HTTP/1.1 404 Not Found\r\n\r\n"
                await client.send(response)
            except Exception:
                pass

    listener = await anyio.create_tcp_listener(local_host=host, local_port=port)
    async with listener:
        await listener.serve(handle)
