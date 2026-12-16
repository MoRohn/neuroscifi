"""Hanging model stand-in: accepts TCP connections on 127.0.0.1:PORT, reads, never answers. Logs connection times."""
import socket, sys, threading, time
port, log = int(sys.argv[1]), open(sys.argv[2], "a")
s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind(("127.0.0.1", port)); s.listen(64)
held = []
def hold(c):
    try:
        while c.recv(65536): pass
    except OSError: pass
    log.write(f"{time.time():.2f} closed\n"); log.flush()
while True:
    c, a = s.accept(); held.append(c); log.write(f"{time.time():.2f} accept {a[1]}\n"); log.flush()
    threading.Thread(target=hold, args=(c,), daemon=True).start()
