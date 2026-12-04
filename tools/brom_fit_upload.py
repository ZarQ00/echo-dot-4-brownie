#!/usr/bin/env python3
"""Sube un FIT de verdad (uboot de la OTA) al preloader, como hace firebreak.

Por que: con el stub de mtkclient (612 B) el preloader responde SIEMPRE lo
mismo, en las tres direcciones probadas (0x100A00, 0x111000, 0x200000) y en
los dos encuadres:

    transferencia completa -> checksum 0x9fb4 (identico al local) -> "ff f7"

0xfff7 no existe en la tabla de 711 codigos de mtkclient (0x1D0D = SLA_ERROR,
0x1D0E = DA_OVERLAP). O sea: no es un codigo conocido; es negativa del
preloader.

Firebreak (Gamer92000/firebreak, mediatek/bl2.py) hace esta misma llamada pero
con una imagen FIT (magic d00dfeed, "U-Boot fitImage for Mediatek SOC") y
espera "00 00" despues del checksum. Esa imagen la tenemos: la particion
uboot de la OTA (970752 B, ota/dump8349/uboot.img).

Este script reproduce esa llamada punto por punto:
    d7 | addr | len | sig=0 | status(2) | datos | checksum(2) | status(2)

No salta salvo --salta (0xD5 ejecuta codigo ARM: hace falta permiso).

Uso:
  ./venv/bin/python tools/brom_fit_upload.py
  ./venv/bin/python tools/brom_fit_upload.py --salta
"""
import os
import socket
import struct
import sys
import time

from mtk import HOST, EVENTS, Tun

TO = 10.0
SEND_DA, JUMP_DA = 0xD7, 0xD5
ADDR = 0x200000          # valor de firebreak (DRAM)
AQUI = os.path.dirname(os.path.abspath(__file__))
FIT = os.environ.get("DOT_UBOOT_IMG",
                      os.path.normpath(os.path.join(AQUI, "..", "ota", "uboot.img")))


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


def subir(t, buffer, etiqueta="subida", pace=0.002, zlp=True, pipe=False,
          trama=64):
    """Trocea en tramas (64 B por defecto, como mtkclient/firebreak).

    26-nov: el puente convierte un ZLP en 1 byte de basura (`bulkDo`:
    req = len ? len : 1), asi que los ZLP se evitan. Y cada trama de 64 B
    esperaba su respuesta antes de mandar la siguiente: ~8 ms de hueco,
    4096 B en 0,5 s, y el chip cortaba entre 1572 y 1920 B. Con pipe=True se
    mandan todas las tramas seguidas y se recogen las respuestas al final,
    para que el flujo llegue sin pausas.
    """
    total = len(buffer)
    n_zlp = 0
    t0 = time.time()
    siguiente = 65536
    tramas = [buffer[o:o + trama] for o in range(0, total, trama)]
    for i, trozo in enumerate(tramas):
        if pipe:
            t.out_nw(trozo)
        else:
            st, _ = t.out(trozo)
            if st:
                off = i * trama
                print(f"  STALL en offset {off} (0x{off:x}) de {total} B "
                      f"[{off} B aceptados]", flush=True)
                return off
        off = i * trama + len(trozo)
        if zlp and off % 0x2000 == 0:
            if pipe:
                t.out_nw(b"")
            else:
                t.out(b"")
            n_zlp += 1
            if pace:
                time.sleep(pace)
        if off >= siguiente:
            dt = time.time() - t0
            print(f"    {off} B en {dt:.1f} s "
                  f"({off / max(dt, 1e-6) / 1024:.1f} KB/s)", flush=True)
            siguiente += 65536
    if pipe:
        if zlp:
            t.out_nw(b"")
            n_zlp += 1
        res = t.drain(len(tramas) + n_zlp)
        malas = [i for i, (s, _) in enumerate(res) if s]
        print(f"  respuestas: {len(res)}, con error: {len(malas)}"
              f"{(' -> ' + str(malas[:5])) if malas else ''}", flush=True)
        if malas:
            off = min(malas) * trama
            print(f"  STALL (pipelined) hacia offset {off} de {total} B",
                  flush=True)
            return off
    elif zlp:
        t.out(b"")
        n_zlp += 1
    print(f"  {total} B enviados en {time.time() - t0:.1f} s, sin STALL "
          f"(ZLP: {n_zlp})", flush=True)
    return None


def secuencia(t, addr, imagen, salta=False, zlp=True, pipe=False,
              trama=64):
    local = checksum(imagen)
    print(f"  SEND_DA addr=0x{addr:08x} len={len(imagen)} sig_len=0 "
          f"checksum local 0x{local:04x}", flush=True)
    eco(t, bytes([SEND_DA]), "SEND_DA")
    eco(t, addr.to_bytes(4, "big"), "addr")
    eco(t, len(imagen).to_bytes(4, "big"), "len")
    eco(t, b"\0\0\0\0", "sig_len")
    st = leer(t, 2, "status pre")
    if st is None or int.from_bytes(st, "big") != 0:
        print(f"  RECHAZADO antes de subir: {st.hex() if st else '-'}", flush=True)
        return False
    print("  status 0x0000: aceptado, subiendo", flush=True)

    stall = subir(t, imagen, zlp=zlp, pipe=pipe, trama=trama)
    time.sleep(0.15)
    if stall is not None:
        try:
            t.ctrl(0x02, 0x01, 0, 0x81, 0)
        except Exception:
            pass

    r = leer(t, 2, "checksum chip", timeout=4.0)
    chk = int.from_bytes(r[:2], "big") if r and len(r) >= 2 else None
    if chk is not None:
        print(f"  checksum 0x{chk:04x} (local 0x{local:04x}) "
              f"{'COINCIDE' if chk == local else 'NO COINCIDE'}", flush=True)
    sta = leer(t, 2, "status carga", timeout=4.0)
    codigo = int.from_bytes(sta, "big") if sta and len(sta) >= 2 else None
    if chk is not None:
        hits = prefijos(chk, imagen)
        total = len(imagen) + (len(imagen) % 2)
        if chk == local and total not in [h for h in hits if h != total]:
            print(f"  -> el chip conto TODOS los {total} B: dato intacto",
                  flush=True)
        elif total in hits:
            print(f"  -> ambiguo: ese valor sale con {len(hits)} longitudes "
                  f"{hits[:4]}", flush=True)
        elif hits:
            print(f"  -> TRUNCADO: el chip solo conto {hits[0]} B de {total} "
                  f"(candidatos {hits[:4]})", flush=True)
        else:
            print("  -> NO coincide con ningun prefijo: los bytes llegaron "
                  "alterados o desordenados", flush=True)
    if codigo is None:
        print("  sin status: la carga no se cerro", flush=True)
        return False
    print(f"  === status de carga 0x{codigo:04x} "
          f"{'-> ACEPTADO' if codigo == 0 else '-> RECHAZADO'} ===", flush=True)
    if stall is not None or codigo != 0:
        return False

    if not salta:
        print("  parando ANTES del JUMP_DA: falta --salta", flush=True)
        return True

    print("  JUMP_DA", flush=True)
    if not eco(t, bytes([JUMP_DA]), "JUMP_DA"):
        return False
    t.out(addr.to_bytes(4, "big"))
    r = leer(t, 4, "addr devuelta", timeout=TO)
    if r != addr.to_bytes(4, "big"):
        print(f"  addr devuelta distinta: {r.hex() if r else '-'}", flush=True)
        return False
    sta = leer(t, 2, "status jump", timeout=TO)
    print(f"  status jump: {sta.hex() if sta else '-'}", flush=True)
    return bool(sta) and int.from_bytes(sta, "big") == 0


def prng(n, semilla=b"dot-usbhost-s3/8512"):
    """Buffer determinista sin tramos de ceros: cualquier truncamiento o
    reordenacion cambia el XOR de prefijo, y ademas es reproducible."""
    import hashlib
    out = bytearray()
    semilla = bytes(semilla)
    while len(out) < n:
        semilla = hashlib.sha256(semilla).digest()
        out += semilla
    return bytes(out[:n])


def prefijo_unico(n, maxseeds=500):
    """Busca una semilla cuyo checksum de longitud completa no coincida con el de
    ningun prefijo anterior: asi ese valor solo puede salir de haber recibido
    todos los bytes."""
    for k in range(maxseeds):
        d = prng(n, b"dot-usbhost-s3/8512#%d" % k)
        v, previos, final = 0, set(), None
        for (w,) in struct.iter_unpack("<H", d):
            previos.add(v)
            v ^= w
        final = v
        if final not in previos:
            return k, d
    return None, None


def prefijos(objetivo, datos):
    """Longitudes de prefijo cuyo XOR LE16 da el valor del chip."""
    if len(datos) % 2:
        datos += b"\0"
    v, hits = 0, []
    for i, (w,) in enumerate(struct.iter_unpack("<H", datos)):
        v ^= w
        if v == objetivo:
            hits.append((i + 1) * 2)
    return hits


def correr(t, addr, salta=False, limite=None, zeros=None, patron=None,
           seed=None, zlp=True, pipe=False, trama=64):
    if patron:
        if seed is None:
            k, imagen = prefijo_unico(patron)
            if imagen is None:
                print("no encontre semilla con prefijos unicos", flush=True)
                return False
            print(f"semilla elegida: #{k} (su checksum completo no colisiona)",
                  flush=True)
        else:
            imagen = prng(patron, b"dot-usbhost-s3/8512#%d" % seed)
            print(f"semilla forzada: #{seed}", flush=True)
        print(f"imagen de {patron} B pseudoaleatorios (sonda de integridad)",
              flush=True)
    elif zeros:
        imagen = b"\x00" * zeros
        print(f"imagen de {zeros} B de ceros (sonda de integridad)", flush=True)
    else:
        if not os.path.exists(FIT):
            print(f"falta {FIT}", flush=True)
            return False
        imagen = open(FIT, "rb").read()
        if limite:
            imagen = imagen[:limite]
            print(f"recortada a {len(imagen)} B (--limit {limite})", flush=True)
    print(f"imagen {len(imagen)} B, magic {imagen[:4].hex(' ')}", flush=True)
    if imagen[:4] != b"\xd0\x0d\xfe\xed":
        print("  aviso: no empieza por d00dfeed", flush=True)
    preparar_linea(t)
    handshake(t)
    return secuencia(t, addr, imagen, salta=salta, zlp=zlp, pipe=pipe,
                     trama=trama)


def vigilar_eventos(segundos=30):
    """Tras el salto: el preloader deja de existir y puede enumerarse otra cosa.
    Se abre UNA conexion de eventos (solo una a la vez) y se vuelca lo que llegue.
    """
    print(f"[ev] escuchando {segundos} s tras el salto...", flush=True)
    t0 = time.time()
    try:
        ev = socket.create_connection((HOST, EVENTS), timeout=5)
    except Exception as e:
        print(f"[ev] no pude conectar: {e}", flush=True)
        return
    ev.settimeout(2.0)
    while time.time() - t0 < segundos:
        try:
            d = ev.recv(8192)
        except socket.timeout:
            continue
        except Exception:
            break
        if not d:
            print("[ev] canal cerrado", flush=True)
            break
        for line in d.decode("utf-8", "replace").splitlines():
            line = line.strip()
            if line:
                print(f"[ev {time.time() - t0:5.1f}s] {line}", flush=True)
    try:
        ev.close()
    except Exception:
        pass


def armar(limit=600, addr=ADDR, salta=False, limite=None, zeros=None,
          patron=None, seed=None, zlp=True, pipe=False, trama=64):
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
                        ok = correr(t, addr, salta=salta, limite=limite,
                                    zeros=zeros, patron=patron, seed=seed,
                                    zlp=zlp, pipe=pipe, trama=trama)
                    finally:
                        t.close()
                    if salta:
                        vigilar_eventos(30)
                    print(f"\n=== RESULTADO: {'ok' if ok else 'fallo'} ===",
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
    global FIT
    argv = sys.argv[1:]
    if "--fit" in argv:
        FIT = argv[argv.index("--fit") + 1]
    if not os.path.exists(FIT):
        print(f"falta la imagen: {FIT}\n"
              "extrae uboot.img de tu propia OTA y pasala con --fit o DOT_UBOOT_IMG",
              file=sys.stderr)
        return 2
    addr = ADDR
    salta = "--salta" in argv
    limite = None
    zeros = None
    patron = None
    if "--limit" in argv:
        limite = int(argv[argv.index("--limit") + 1], 0)
    if "--zeros" in argv:
        zeros = int(argv[argv.index("--zeros") + 1], 0)
    if "--pattern" in argv:
        patron = int(argv[argv.index("--pattern") + 1], 0)
    seed = None
    if "--seed" in argv:
        seed = int(argv[argv.index("--seed") + 1], 0)
    zlp = "--nozlp" not in argv
    pipe = "--pipe" in argv
    trama = 64
    if "--trama" in argv:
        trama = int(argv[argv.index("--trama") + 1], 0)
    if "--addr" in argv:
        addr = int(argv[argv.index("--addr") + 1], 0)
    print(f"=== FIT uboot -> 0x{addr:08x} (firebreak){' + JUMP' if salta else ''}"
          f"{' limite=' + str(limite) if limite else ''} ===", flush=True)
    if "--now" in argv:
        ok = correr(Tun(), addr, salta=salta, limite=limite, zeros=zeros,
                    patron=patron, seed=seed, zlp=zlp, pipe=pipe,
                    trama=trama)
    else:
        ok = armar(addr=addr, salta=salta, limite=limite, zeros=zeros,
                   patron=patron, seed=seed, zlp=zlp, pipe=pipe, trama=trama)
    print(f"\n=== RESULTADO: {'ok' if ok else 'fallo'} ===", flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
