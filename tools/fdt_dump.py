#!/usr/bin/env python3
"""Lector minimo de FDT/FIT en Python puro (sin libfdt, sin dtc).

Uso: fdt_dump.py imagen.img [--data]

Parsea la cabecera FDT, el bloque de estructura y el de strings, e imprime el
arbol de nodos y propiedades. Con --data indica donde esta el payload real.
"""
import struct
import sys

FDT_MAGIC = 0xD00DFEED
BEGIN_NODE, END_NODE, PROP, NOP, END = 1, 2, 3, 4, 9


def align4(n):
    return (n + 3) & ~3


def dump(path, mostrar_datos=False):
    blob = open(path, "rb").read()
    (magic, total, off_struct, off_strings, off_rsv, version, lastcomp,
     cpuid, size_strings, size_struct) = struct.unpack(">10I", blob[:40])
    if magic != FDT_MAGIC:
        print(f"{path}: NO es un FDT (magic {magic:#010x})")
        return 1
    print(f"{path}  ({len(blob)} B)")
    print(f"  FDT v{version} (compat {lastcomp})  totalsize={total}")
    print(f"  struct@{off_struct} ({size_struct} B)  strings@{off_strings} ({size_strings} B)")
    print(f"  rsvmap@{off_rsv}")
    if total != len(blob):
        print(f"  AVISO: totalsize {total} != fichero {len(blob)}")

    pos = off_struct
    prof = 0
    end = off_struct + size_struct
    while pos < end:
        tok, = struct.unpack(">I", blob[pos:pos + 4])
        pos += 4
        if tok == BEGIN_NODE:
            fin = blob.index(b"\0", pos)
            nombre = blob[pos:fin].decode("utf-8", "replace")
            pos = align4(fin + 1)
            print("  " * prof + f"/{nombre or ''}" if prof else "(root)")
            prof += 1
        elif tok == END_NODE:
            prof -= 1
        elif tok == PROP:
            ln, nameoff = struct.unpack(">II", blob[pos:pos + 8])
            pos += 8
            valor = blob[pos:pos + ln]
            pos = align4(pos + ln)
            fin = blob.index(b"\0", off_strings + nameoff)
            nombre = blob[off_strings + nameoff:fin].decode("utf-8", "replace")
            resumen = texto_prop(nombre, valor, mostrar_datos)
            print("  " * prof + f"{nombre} = {resumen}")
        elif tok == NOP:
            pass
        elif tok == END:
            break
        else:
            print(f"  token desconocido {tok} en {pos - 4}")
            return 1
    return 0


def texto_prop(nombre, valor, mostrar_datos):
    if nombre in ("data", "data-position", "data-offset") and not mostrar_datos:
        if nombre == "data":
            return f"<{len(valor)} B inline>"
        return f"<{struct.unpack('>I', valor)[0]}>"
    if len(valor) % 4 == 0 and len(valor) <= 64 and nombre != "data":
        try:
            nums = struct.unpack(f">{len(valor) // 4}I", valor)
            hexa = " ".join(f"{n:#x}" if n > 0xFFFF else str(n) for n in nums)
            return f"<{hexa}>"
        except struct.error:
            pass
    try:
        txt = valor.split(b"\0")[0].decode("utf-8")
        if txt.isprintable() and txt:
            return f'"{txt}"'
    except UnicodeDecodeError:
        pass
    return "<" + valor[:32].hex() + (">" if len(valor) > 32 else ">") + f" ({len(valor)} B)"


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(dump(sys.argv[1], "--data" in sys.argv))
