#!/usr/bin/env python3
"""
dot_uart_log.py — captura el puente UART del ESP32 y lo guarda con marcas de tiempo.

Uso:
    python3 dot_uart_log.py <IP_DEL_ESP32> [puerto] [--raw]

  --raw   guarda bytes tal cual (sin timestamps). Util si esperas binario.

Genera:
    capturas/dot-YYYYmmdd-HHMMSS.log     (texto legible, con marcas)
    capturas/dot-YYYYmmdd-HHMMSS.bin     (copia cruda exacta, siempre)
"""

import argparse
import os
import socket
import sys
import time
from datetime import datetime, timezone

BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "capturas")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("host")
    ap.add_argument("port", nargs="?", type=int, default=2323)
    ap.add_argument("--raw", action="store_true")
    args = ap.parse_args()

    os.makedirs(BASE, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    log_path = os.path.join(BASE, f"dot-{stamp}.log")
    bin_path = os.path.join(BASE, f"dot-{stamp}.bin")

    print(f"[i] conectando a {args.host}:{args.port}")
    try:
        s = socket.create_connection((args.host, args.port), timeout=10)
    except OSError as e:
        print(f"[!] no puedo conectar: {e}", file=sys.stderr)
        return 1
    s.settimeout(None)
    print(f"[i] guardando en {log_path}")
    print("[i] Ctrl-C para parar\n")

    line_start = True
    t0 = time.monotonic()
    total = 0

    with open(log_path, "wb") as flog, open(bin_path, "wb") as fbin:
        try:
            while True:
                chunk = s.recv(4096)
                if not chunk:
                    print("\n[i] el ESP32 cerro la conexion")
                    break
                total += len(chunk)
                fbin.write(chunk)
                fbin.flush()

                if args.raw:
                    sys.stdout.buffer.write(chunk)
                    sys.stdout.buffer.flush()
                    continue

                # texto con marca de tiempo al principio de cada linea
                out = bytearray()
                for b in chunk:
                    if line_start:
                        el = time.monotonic() - t0
                        out += f"[{el:8.3f}s] ".encode()
                        line_start = False
                    out.append(b)
                    if b == 0x0A:
                        line_start = True
                if not line_start:
                    # sin salto de linea: no marcamos la siguiente continuacion
                    pass
                flog.write(out)
                flog.flush()
                sys.stdout.buffer.write(out)
                sys.stdout.buffer.flush()
        except KeyboardInterrupt:
            print("\n[i] parado por el usuario")
        finally:
            s.close()

    print(f"\n[i] {total} bytes recibidos")
    print(f"[i] texto: {log_path}")
    print(f"[i] crudo: {bin_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
