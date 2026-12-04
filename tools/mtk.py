#!/usr/bin/env python3
"""Cliente minimo para el preloader MTK (0e8d:2000) a traves del puente S3.

Protocolo del tunel (DOT_BRIDGE:2326):
  OUT   : [0x01][len lo][len hi][payload]        -> [st][len lo][len hi][...]
  IN    : [0x02][len lo][len hi]                 -> [st][len lo][len hi][datos]
  CTRL  : [0x03][len lo][len hi][setup 8][out]   -> [st][len lo][len hi][in]

Handshake (igual que mtkclient Library/Port.py):
  SET_LINE_CODING 921600 8N1 -> SET_CONTROL_LINE_STATE(DTR|RTS)
  enviar 0xA0 0x0A 0x50 0x05 byte a byte, leyendo el eco ~byte
"""
import socket, struct, sys, time, json, os

HOST = os.environ.get("DOT_BRIDGE", "127.0.0.1")
EVENTS, TUNNEL = 2325, 2326

class Tun:
    def __init__(self, host=HOST, port=TUNNEL, timeout=3.0):
        self.s = socket.create_connection((host, port), timeout=timeout)
        self.s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.s.settimeout(timeout)

    def _read(self, n):
        b = b""
        while len(b) < n:
            d = self.s.recv(n - len(b))
            if not d:
                raise ConnectionError("tunel cerrado")
            b += d
        return b

    def _resp(self):
        h = self._read(3)
        st, ln = h[0], h[1] | (h[2] << 8)
        data = self._read(ln) if ln else b""
        return st, data

    def out(self, payload):
        self.s.sendall(bytes([0x01, len(payload) & 0xFF, (len(payload) >> 8) & 0xFF]) + payload)
        return self._resp()

    def out_nw(self, payload):
        """OUT sin esperar respuesta (pipelining). El hueco de un round-trip por
        trama (~8 ms) parece cerrar la ventana de recepcion del preloader."""
        self.s.sendall(bytes([0x01, len(payload) & 0xFF, (len(payload) >> 8) & 0xFF]) + payload)

    def drain(self, n):
        return [self._resp() for _ in range(n)]

    def inn(self, n, timeout=None):
        # El puente tiene su propio timeout interno de 2 s: si el cliente espera
        # menos, la respuesta atrasada se lee como respuesta de la peticion
        # siguiente y el tunel se desincroniza. Nunca menos de 3 s.
        if timeout:
            self.s.settimeout(max(timeout, 3.0))
        try:
            self.s.sendall(bytes([0x02, n & 0xFF, (n >> 8) & 0xFF]))
            return self._resp()
        finally:
            if timeout:
                self.s.settimeout(6.0)

    def ctrl(self, bm, req, val, idx, length, data=b""):
        setup = struct.pack("<BBHHH", bm, req, val, idx, length)
        payload = setup + data
        self.s.sendall(bytes([0x03, len(payload) & 0xFF, (len(payload) >> 8) & 0xFF]) + payload)
        return self._resp()

    def close(self):
        try: self.s.close()
        except Exception: pass


def wait_mtk(limit=180):
    """Espera un dev con vid 0e8d en el puerto de eventos."""
    t0 = time.time()
    while time.time() - t0 < limit:
        try:
            s = socket.create_connection((HOST, EVENTS), timeout=5)
            s.settimeout(2)
            buf = b""
            try:
                while True:
                    d = s.recv(8192)
                    if not d: break
                    buf += d
            except socket.timeout:
                pass
            s.settimeout(120 + limit)
            while time.time() - t0 < limit:
                d = s.recv(8192)
                if not d: break
                for line in d.decode("utf-8", "replace").splitlines():
                    line = line.strip()
                    if "0e8d" in line and '"dev"' in line:
                        print("[evento]", line)
                        s.close()
                        return True
                    if '"ready"' in line:
                        print("[evento]", line)
        except Exception as e:
            print("[eventos]", e)
            time.sleep(1)
    return False


def handshake(t):
    # SET_LINE_CODING: 921600 8N1
    lc = struct.pack("<IBBB", 921600, 0, 8, 1)
    st, _ = t.ctrl(0x21, 0x20, 0, 0, 7, lc)
    print(f"SET_LINE_CODING   -> st={st}")
    time.sleep(0.02)
    # SET_CONTROL_LINE_STATE: DTR | RTS
    st, _ = t.ctrl(0x21, 0x22, 0x03, 0, 0)
    print(f"SET_CONTROL_LINE   -> st={st}")
    time.sleep(0.02)

    start = b"\xa0\x0a\x50\x05"
    got = b""
    for i, b in enumerate(start):
        st, _ = t.out(bytes([b]))
        if st != 0:
            print(f"  out {b:02x} -> st={st}")
            return False
        time.sleep(0.005)
        st, echo = t.inn(1, timeout=6.0)
        if st != 0 or len(echo) != 1:
            print(f"  in  -> st={st} len={len(echo)}")
            return False
        exp = (~b) & 0xFF
        print(f"  {b:02x} -> eco {echo[0]:02x} (esperado {exp:02x}) {'OK' if echo[0]==exp else 'MAL'}")
        if echo[0] != exp:
            return False
        got += echo
    return got == bytes(~b & 0xFF for b in start)


def run_armed(limit=300):
    """Tunel abierto de antemano; dispara el handshake en cuanto el preloader
    aparezca y quede reclamado. Evita perder la ventana por latencia."""
    t = Tun()
    ev = socket.create_connection((HOST, EVENTS), timeout=5)
    ev.settimeout(1.0)
    buf = b""
    try:                                   # descartar el ring historico
        while True:
            d = ev.recv(8192)
            if not d: break
            buf += d
    except socket.timeout:
        pass
    print("armado: tunel y eventos abiertos, esperando 0e8d...", flush=True)
    t0 = time.time()
    mtk_pending = False
    ev.settimeout(120 + limit)
    try:
        while time.time() - t0 < limit:
            d = ev.recv(8192)
            if not d:
                break
            for line in d.decode("utf-8", "replace").splitlines():
                line = line.strip()
                if not line:
                    continue
                print(f"[evento] {line}", flush=True)
                if '"dev"' in line and "0e8d" in line:
                    mtk_pending = True
                elif mtk_pending and '"ready"' in line:
                    print(">>> preloader reclamado, lanzando handshake", flush=True)
                    ok = handshake(t)
                    print("\n== RESULTADO ==", "HANDSHAKE OK" if ok else "FALLO", flush=True)
                    return ok
                elif '"gone"' in line:
                    mtk_pending = False
    finally:
        ev.close()
        t.close()
    print("no aparecio el preloader")
    return False


if __name__ == "__main__":
    if "--wait" in sys.argv:
        print("esperando preloader MTK (0e8d)...")
        if not wait_mtk():
            print("no aparecio")
            sys.exit(1)
        t = Tun()
    elif "--armed" in sys.argv:
        sys.exit(0 if run_armed() else 1)
    else:
        t = Tun()
    try:
        ok = handshake(t)
        print("\n== RESULTADO ==", "HANDSHAKE OK" if ok else "FALLO")
    finally:
        t.close()
