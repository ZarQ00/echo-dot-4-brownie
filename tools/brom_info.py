#!/usr/bin/env python3
"""Pregunta al BROM/preloader del Dot 4 por su configuracion de seguridad.

Medido antes: SEND_DA (0xD7) acepta y el checksum cuadra, pero devuelve un
segundo word 0xfff7 y JUMP_DA (0xD5) hace STALL. Antes de seguir a ciegas,
esto lee la tabla de seguridad del chip, que es lo que decide si un DA sin
firmar puede ejecutarse.

Comandos (mtkclient/Library/mtk_preloader.py), todos de solo lectura:

  0xD8 GET_TARGET_CONFIG  -> echo + 6 B: u32 flags, u16 status
        bit0 SBC   bit1 SLA   bit2 DAA    bit3 SWJTAG  bit4 EPP
        bit5 CERT  bit6 MEMREAD bit7 MEMWRITE  bit8 CMD_C8 bloqueado
        (SLA o DAA activos => el DA debe ir firmado)
  0xFB GET_PL_CAP         -> echo + 8 B: dos u32
  0xFC GET_HW_SW_VER      -> echo + 8 B: cuatro u16
  0xFD GET_HW_CODE        -> echo + 4 B
  0xFE GET_BL_VER         -> echo + 1 B: si devuelve 0xfe es BROM; si >2, preloader
  0xE7 GET_SOC_ID         -> tras 0xFE: echo + u32 len + datos + u16 status

Un comando desconocido hace STALL y mata el endpoint: se para en el primero
que falle. Nada escribe.

Uso: ./venv/bin/python tools/brom_info.py
"""
import socket
import struct
import sys
import time

from mtk import HOST, EVENTS, Tun

TO = 6.0
BITS = ((0x001, "SBC"), (0x002, "SLA"), (0x004, "DAA"), (0x008, "SWJTAG"),
        (0x010, "EPP"), (0x020, "CERT"), (0x040, "MEMREAD"),
        (0x080, "MEMWRITE"), (0x100, "CMD_C8 bloqueado"))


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
            raise Stop(f"handshake {b:02x} st={st}")
    print("  handshake OK", flush=True)


def cmd(t, codigo, largo, nombre):
    """mtk_cmd: escribir 1 B, esperar eco, leer `largo` bytes."""
    st, _ = t.out(bytes([codigo]))
    if st:
        raise Stop(f"0x{codigo:02x} {nombre}: OUT st={st} (STALL)")
    st, eco = t.inn(1, timeout=TO)
    print(f"  0x{codigo:02x} {nombre:<20} eco "
          f"{eco.hex() if eco else '-'} st={st}", flush=True)
    if largo == 0:
        return b""
    try:
        st, d = t.inn(largo, timeout=TO)
    except socket.timeout:
        print(f"       sin datos ({largo} B esperados)", flush=True)
        return b""
    print(f"       {len(d)} B {d.hex(' ') if d else '-'}", flush=True)
    return d


def util(t):
    print("\n--- 0xD8 GET_TARGET_CONFIG: la tabla de seguridad ---", flush=True)
    d = cmd(t, 0xD8, 6, "GET_TARGET_CONFIG")
    if len(d) < 6:
        print("  respuesta corta o vacia: no se puede interpretar", flush=True)
        return
    flags, status = struct.unpack(">IH", d[:6])
    print(f"  flags = 0x{flags:08x}   status = 0x{status:04x}", flush=True)
    for bit, nombre in BITS:
        print(f"    {'SI' if flags & bit else 'no'}  {nombre}", flush=True)
    if flags & 0x006:
        print("  >>> SLA/DAA ACTIVOS: el DA tiene que ir FIRMADO. Muro real.",
              flush=True)
    else:
        print("  >>> ni SLA ni DAA: un DA sin firmar deberia poder ejecutarse.",
              flush=True)


def plcap(t):
    print("\n--- 0xFB GET_PL_CAP ---", flush=True)
    d = cmd(t, 0xFB, 8, "GET_PL_CAP")
    if len(d) >= 8:
        a, b = struct.unpack(">II", d[:8])
        print(f"  {a:#010x} {b:#010x}", flush=True)


def hwsw(t):
    print("\n--- 0xFC GET_HW_SW_VER ---", flush=True)
    d = cmd(t, 0xFC, 8, "GET_HW_SW_VER")
    if len(d) >= 8:
        print(f"  u16 x4 = {struct.unpack('>HHHH', d[:8])}", flush=True)


def hwcode(t):
    print("\n--- 0xFD GET_HW_CODE ---", flush=True)
    d = cmd(t, 0xFD, 4, "GET_HW_CODE")
    if len(d) >= 4:
        v = struct.unpack(">I", d[:4])[0]
        print(f"  hwcode = 0x{v:04x}"
              f"{'  (MT8512)' if v == 0x8512 else ''}", flush=True)


def blver(t):
    print("\n--- 0xFE GET_BL_VER: BROM o preloader? ---", flush=True)
    d = cmd(t, 0xFE, 1, "GET_BL_VER")
    if not d:
        return None
    if d[0] == 0xFE:
        print("  === BROM ===  (devuelve el propio comando)", flush=True)
        return "brom"
    print(f"  === PRELOADER === (devuelve 0x{d[0]:02x}, no 0xfe)", flush=True)
    return "preloader"


def socid(t):
    print("\n--- 0xE7 GET_SOC_ID ---", flush=True)
    try:
        cmd(t, 0xFE, 1, "prefijo BL_VER")
        st, _ = t.out(bytes([0xE7]))
        if st:
            raise Stop(f"0xE7 OUT st={st}")
        st, eco = t.inn(1, timeout=TO)
        print(f"  0xE7 eco {eco.hex() if eco else '-'} st={st}", flush=True)
        st, d = t.inn(4, timeout=TO)
        if len(d) < 4:
            print("  sin longitud", flush=True)
            return
        n = struct.unpack(">I", d[:4])[0]
        print(f"  longitud {n} B", flush=True)
        if not 0 < n <= 256:
            return
        st, datos = t.inn(n, timeout=TO)
        print(f"  socid {datos.hex(' ')}", flush=True)
        st, st2 = t.inn(2, timeout=2.0)
        print(f"  status {st2.hex() if st2 else '-'}", flush=True)
    except Stop as e:
        print(f"  {e}", flush=True)


def sondear(t):
    preparar_linea(t)
    handshake(t)
    for paso in (util, plcap, hwsw, hwcode, blver, socid):
        try:
            paso(t)
        except Stop as e:
            print(f"\n  CORTE en {paso.__name__}: {e}", flush=True)
            print("  (endpoint muerto; hace falta otro ciclo de 12 V)",
                  flush=True)
            break


def armar(limit=600):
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
                        sondear(t)
                    finally:
                        t.close()
                    print("\n=== FIN ===", flush=True)
                    return True
    finally:
        try:
            ev.close()
        except Exception:
            pass
    print("no aparecio el preloader", flush=True)
    return False


def main():
    print("=== config de seguridad del BROM (solo lectura) ===", flush=True)
    if "--now" in sys.argv:
        t = Tun()
        try:
            sondear(t)
        finally:
            t.close()
    else:
        armar()


if __name__ == "__main__":
    main()
