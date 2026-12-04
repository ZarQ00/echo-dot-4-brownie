#!/usr/bin/env python3
"""Escucha eventos JSON del detector USB host (ESP32-S3) y los guarda con marca de tiempo."""
import os, socket, sys, time, datetime

HOST = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("DOT_BRIDGE", "127.0.0.1")
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 2325
OUT = sys.argv[3] if len(sys.argv) > 3 else os.environ.get("DOT_CAPTURE", "usbhost.log")

while True:
    try:
        s = socket.create_connection((HOST, PORT), timeout=5)
        # keepalive agresivo + timeout de lectura: si el ESP32 se resetea sin cerrar
        # el socket, el TCP se queda medio abierto y el listener moriria en silencio.
        s.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        for opt, val in (("TCP_KEEPIDLE", 5), ("TCP_KEEPINTVL", 3), ("TCP_KEEPCNT", 3)):
            if hasattr(socket, opt):
                s.setsockopt(socket.IPPROTO_TCP, getattr(socket, opt), val)
        s.settimeout(600)  # el firmware reenvia el ring al conectar; con timeout corto
                            # se reconecta cada 25 s y duplica 24 lineas de historico
        print(f"[{datetime.datetime.now():%H:%M:%S}] conectado a {HOST}:{PORT}", flush=True)
        buf = b""
        while True:
            d = s.recv(4096)
            if not d:
                raise ConnectionError("cerrado por el dispositivo")
            buf += d
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                line = line.decode("utf-8", "replace").strip()
                if not line:
                    continue
                ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                rec = f"{ts} {line}"
                print(rec, flush=True)
                with open(OUT, "a") as f:
                    f.write(rec + "\n")
    except socket.timeout:
        print(f"[{datetime.datetime.now():%H:%M:%S}] 25 s sin datos; reconecto", flush=True)
    except Exception as e:
        print(f"[{datetime.datetime.now():%H:%M:%S}] {e}; reintento en 3 s", flush=True)
        time.sleep(3)
