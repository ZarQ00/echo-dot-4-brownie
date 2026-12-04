#!/usr/bin/env python3
"""Carga el DA en SRAM y salta a el (0xD7 SEND_DA + 0xD5 JUMP_DA).

Medido antes (capturas/brom-send-da.log, 2026-11-26 21:48 UTC):
  0xD7(1B) + addr=0x100A00 + len=612 + sig=0  -> status 0x0000 (ACEPTA)
  612 B enviados -> el chip devuelve 9f b4 = nuestro checksum (XOR LE16, BE)
  siguiente 0xD7 -> STALL (normal: tras un SEND_DA aceptado el chip sale del
                   modo comando, ya no atiende ordenes sueltas)

Este script hace la secuencia completa de mtkclient (Library/mtk_preloader.py):

  send_da:  echo d7 | echo addr | echo len | echo sig | rword status
            upload 612 B en trozos de wMaxPacketSize
            rword(2) -> (checksum, status)
  jump_da:  echo d5 | write addr (4 B BE, sin eco) | rdword -> debe devolver addr
            rword -> status debe ser 0

Ejecuta codigo ARM en el SoC. Es RAM, no flash: si el payload no encaja, el
equipo se cuelga y se recupera quitando el 12 V. NO se escribe ni se lee flash
en este script.

Uso:
  ./venv/bin/python tools/brom_jump_da.py            # arma y espera el ciclo
  ./venv/bin/python tools/brom_jump_da.py --addr 0x100a00 --len 612
"""
import os
import socket
import struct
import sys
import time

from mtk import HOST, EVENTS, Tun

TO = 6.0
SEND_DA, JUMP_DA = 0xD7, 0xD5
ADDR = 0x100A00
PAYLOAD = os.environ.get("DOT_DA_PAYLOAD", os.path.normpath(os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "..", "mtkclient", "mtkclient", "payloads", "mt8512_payload.bin")))


class Stop(Exception):
    pass


def preparar_linea(t):
    lc = struct.pack("<IBBB", 921600, 0, 8, 1)
    t.ctrl(0x21, 0x20, 0, 0, 7, lc)
    time.sleep(0.02)
    t.ctrl(0x21, 0x22, 0x03, 0, 0)
    time.sleep(0.02)


def handshake(t):
    for b in b"\xa0\x0a\x50\x05":
        st, _ = t.out(bytes([b]))
        if st:
            raise Stop(f"out {b:02x} st={st}")
        time.sleep(0.005)
        st, echo = t.inn(1, timeout=TO)
        if st != 0 or len(echo) != 1 or echo[0] != ((~b) & 0xFF):
            raise Stop(f"handshake {b:02x}: {echo.hex() if echo else '-'} st={st}")
    print("  handshake OK", flush=True)


def eco(t, crudo, etiqueta):
    st, _ = t.out(crudo)
    if st:
        raise Stop(f"OUT {etiqueta} {crudo.hex()} st={st}")
    st, d = t.inn(len(crudo), timeout=TO)
    ok = (st == 0 and d == crudo)
    print(f"    {etiqueta:<9} {crudo.hex(' '):<12} eco "
          f"{(d.hex(' ') if d else '-'):<12} {'OK' if ok else 'MAL'}", flush=True)
    return ok


def leer(t, n, etiqueta, timeout=TO):
    try:
        st, d = t.inn(n, timeout=timeout)
    except socket.timeout:
        print(f"    {etiqueta}: timeout", flush=True)
        return None
    print(f"    {etiqueta}: {d.hex(' ') if d else '-'} st={st}", flush=True)
    return d


def checksum(data):
    p = data + b"\0" * (len(data) % 2)
    v = 0
    for (w,) in struct.iter_unpack("<H", p):
        v ^= w
    return v


def secuencia(t, addr, imagen):
    largo = len(imagen)
    local = checksum(imagen)
    print(f"  SEND_DA addr=0x{addr:08x} len={largo} checksum local "
          f"0x{local:04x}", flush=True)
    eco(t, bytes([SEND_DA]), "SEND_DA")
    eco(t, addr.to_bytes(4, "big"), "addr")
    eco(t, largo.to_bytes(4, "big"), "len")
    eco(t, b"\0\0\0\0", "sig_len")
    st = leer(t, 2, "status")
    if st is None or int.from_bytes(st, "big") != 0:
        print(f"  RECHAZADO: status {st.hex() if st else '-'}", flush=True)
        return False
    print("  status 0x0000: aceptado, subiendo", flush=True)

    # mtkclient trocea por wMaxPacketSize (64 B aqui) y manda un ZLP por
    # cada 0x2000. Se sigue igual: si el chip espera los ZLP, no mandarlos
    # rompe la cuenta.
    for off in range(0, largo, 64):
        trozo = imagen[off:off + 64]
        stx, _ = t.out(trozo)
        if stx:
            raise Stop(f"bloque {off} st={stx}")
        if (off + 64) % 0x2000 == 0:
            t.out(b"")
    t.out(b"")
    time.sleep(0.12)
    print(f"  {largo} B enviados", flush=True)

    # El chip entrega 2 + 2 bytes, no 4 de golpe: si se piden 4 el puente
    # devuelve paquete corto de 2 (medido el 26-nov a las 21:53). Se lee dos
    # veces y el segundo word se tolera ausente.
    r = leer(t, 2, "checksum")
    if r is None or len(r) < 2:
        print("  sin checksum de la carga", flush=True)
        return False
    chk = int.from_bytes(r[:2], "big")
    print(f"  checksum del chip 0x{chk:04x} (local 0x{local:04x}) "
          f"{'COINCIDE' if chk == local else 'NO COINCIDE'}", flush=True)
    if chk not in (local, 0):
        print("  checksum distinto: NO se salta", flush=True)
        return False
    sta = leer(t, 2, "status carga", timeout=2.0)
    if sta:
        print(f"  status de carga 0x{int.from_bytes(sta, 'big'):04x} "
              f"(no se exige: el checksum es la prueba)", flush=True)
    else:
        print("  sin segundo word: se continua igual", flush=True)

    # Drenar TODO lo que quede en el IN antes de mandar el 0xD5. Evidencia del
    # 26-nov 22:06: cuando el chip tiene bytes sin leer, un OUT nuevo le hace
    # STALL (paso con 0xFD/0xD8/0xFE). Si tras el SEND_DA queda algo mas que
    # el ff f7, ese residuo es la causa del STALL del JUMP_DA y no el comando.
    print("  drenando IN antes del salto", flush=True)
    for i in range(6):
        try:
            st, d = t.inn(8, timeout=TO)
        except socket.timeout:
            print(f"    drenaje {i+1}: timeout (vacio)", flush=True)
            break
        if st or not d:
            print(f"    drenaje {i+1}: st={st}, vacio", flush=True)
            break
        print(f"    drenaje {i+1}: {len(d)} B {d.hex(' ')}", flush=True)

    print("  JUMP_DA", flush=True)
    if not eco(t, bytes([JUMP_DA]), "JUMP_DA"):
        print("  el chip no acepta JUMP_DA", flush=True)
        return False
    stx, _ = t.out(addr.to_bytes(4, "big"))
    if stx:
        print(f"  escritura de addr st={stx}", flush=True)
        return False
    r = leer(t, 4, "addr devuelta", timeout=TO)
    if r is None or r != addr.to_bytes(4, "big"):
        print(f"  la addr devuelta no coincide: "
              f"{r.hex() if r else '-'} != {addr.to_bytes(4, 'big').hex()}", flush=True)
        return False
    sta = leer(t, 2, "status jump", timeout=TO)
    if sta is None:
        return False
    codigo = int.from_bytes(sta, "big")
    print(f"  === SALTO {'OK' if codigo == 0 else 'CON ERROR'} "
          f"(0x{codigo:04x}) ===", flush=True)
    return codigo == 0


def correr(t, addr):
    if not os.path.exists(PAYLOAD):
        print(f"falta {PAYLOAD}", flush=True)
        return False
    imagen = open(PAYLOAD, "rb").read()
    print(f"payload {len(imagen)} B", flush=True)
    preparar_linea(t)
    handshake(t)
    return secuencia(t, addr, imagen)


def armar(limit=600, addr=ADDR):
    t = Tun()
    ev = socket.create_connection((HOST, EVENTS), timeout=5)
    ev.settimeout(1.0)
    try:
        while True:
            if not ev.recv(8192):
                break
    except socket.timeout:
        pass
    print("armado: esperando 0e8d...", flush=True)
    t0, pend = time.time(), False
    ev.settimeout(120 + limit)
    try:
        while time.time() - t0 < limit:
            try:
                d = ev.recv(8192)
            except socket.timeout:
                continue
            if not d:
                break
            for line in d.decode("utf-8", "replace").splitlines():
                line = line.strip()
                if not line:
                    continue
                if '"dev"' in line:
                    print(f"[ev] {line}", flush=True)
                    pend = ("0e8d" in line)
                elif '"gone"' in line:
                    pend = False
                elif pend and '"ready"' in line:
                    print(f"[ev] {line}", flush=True)
                    print(">>> preloader reclamado: disparo YA", flush=True)
                    ev.close()
                    try:
                        ok = correr(t, addr)
                    finally:
                        t.close()
                    print(f"\n=== RESULTADO: "
                          f"{'DA EJECUTANDO' if ok else 'sin salto'} ===",
                          flush=True)
                    return ok
    finally:
        try:
            ev.close()
        except Exception:
            pass
    print("no aparecio el preloader", flush=True)
    return False


def main():
    global PAYLOAD
    argv = sys.argv[1:]
    if "--payload" in argv:
        PAYLOAD = argv[argv.index("--payload") + 1]
    addr = ADDR
    if "--addr" in argv:
        addr = int(argv[argv.index("--addr") + 1], 0)
    print(f"=== SEND_DA + JUMP_DA en 0x{addr:08x} ===", flush=True)
    if "--now" in argv:
        ok = correr(Tun(), addr)
        print(f"\n=== RESULTADO: {'DA EJECUTANDO' if ok else 'sin salto'} ===",
              flush=True)
    else:
        ok = armar(addr=addr)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
