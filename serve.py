from waitress import serve
from app import app
import socket
import logging

logging.basicConfig(level=logging.INFO)

if __name__ == "__main__":
    ip = socket.gethostbyname(socket.gethostname())
    port = 8080
    print(f"Server: http://{ip}:{port}")
    print(f"Dashboard: http://{ip}:{port}/dashboard")

    serve(app, host="0.0.0.0", port=port, threads=8, ident="HackMaze")
