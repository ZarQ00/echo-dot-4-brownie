#!/usr/bin/env python3
"""Cliente fastboot minimo sobre el puente USB->TCP del ESP32-S3.

  python3 tools/fb.py getvar:version
  python3 tools/fb.py oem device-info
  python3 tools/fb.py download:ruta.bin     (envia el fichero, luego hay que dar 'flash:<part>' con --continue)

Protocolo del tunel (firmware/s3):
  peticion  : [tipo][len_lo][len_hi][payload]
              tipo 0x01 = OUT (payload = bytes a enviar al endpoint)
              tipo 0x02 = IN  (len = bytes maximos a leer)
  respuesta : [status][len_lo][len_hi][payload]   status 0 = ok
"""
import os
import socket
import sys
import time

HOST = os.environ.get("DOT_BRIDGE", "127.0.0.1")
PORT = 2326


class Link:
    def __init__(self, host=HOST, port=PORT, timeout=10.0):
        self.s = socket.create_connection((host, port), timeout=timeout)
        self.s.settimeout(timeout)

    def close(self):
        self.s.close()

    def _recv(self, n):
        buf = b""
        while len(buf) < n:
            d = self.s.recv(n - len(buf))
            if not d:
                raise ConnectionError("tunel cerrado")
            buf += d
        return buf

    def _resp(self):
        h = self._recv(3)
        status = h[0]
        ln = h[1] | (h[2] << 8)
        data = self._recv(ln) if ln else b""
        return status, data

    def out(self, data: bytes):
        self.s.sendall(bytes([0x01, len(data) & 0xFF, (len(data) >> 8) & 0xFF]) + data)
        # El firmware devuelve en la cabecera el numero de bytes ENVIADOS pero sin
        # payload detras: se lee solo la cabecera de 3 bytes y se ignora el campo len.
        h = self._recv(3)
        return h[0], b""

    def inp(self, n: int):
        self.s.sendall(bytes([0x02, n & 0xFF, (n >> 8) & 0xFF]))
        return self._resp()


def chunks(data, n):
    for i in range(0, len(data), n):
        yield data[i:i + n]


def read_response(link, verbose=True):
    """Lee paquetes hasta encontrar una linea de estado fastboot."""
    for _ in range(12):
        status, data = link.inp(64)
        if status != 0:
            raise RuntimeError(f"transferencia IN fallida (status {status})")
        if not data:
            continue
        txt = data.decode("ascii", "replace").rstrip("\x00")
        if txt.startswith("INFO"):
            if verbose:
                print(f"[INFO] {txt[4:]}")
            continue
        return txt
    raise RuntimeError("respuesta fastboot no reconocida")


def send_command(link, cmd, verbose=True):
    link.out(cmd.encode("ascii"))
    return read_response(link, verbose)


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return 1
    link = Link()
    rc = 0
    try:
        for cmd in args:
            if cmd.startswith("download:"):
                path = cmd.split(":", 1)[1]
                with open(path, "rb") as f:
                    blob = f.read()
                print(f"-> download:{len(blob)} bytes ({path})")
                resp = send_command(link, f"download:{len(blob):08x}")
                print(f"<- {resp}")
                if not resp.startswith("DATA"):
                    rc = 1
                    continue
                t0 = time.time()
                for part in chunks(blob, 1024):
                    status, _ = link.out(part)
                    if status != 0:
                        print("!! transferencia OUT fallida")
                        rc = 1
                        break
                print(f"   enviado en {time.time() - t0:.2f} s; respuesta:")
                print(f"<- {read_response(link)}")
                continue
            print(f"-> {cmd}")
            resp = send_command(link, cmd)
            print(f"<- {resp}")
            if resp.startswith("FAIL"):
                rc = 1
    finally:
        link.close()
    return rc


if __name__ == "__main__":
    sys.exit(main())
