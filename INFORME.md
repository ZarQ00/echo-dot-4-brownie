# Fase 1 — Comparación firmware Echo Dot 4 (brownie) vs Echo Dot 5 (cannoli)

Fecha: 2026-11-22. Sin tocar hardware. Solo descarga, extracción y comparación.

## Fuentes (FTVDB, registros públicos)
- brownie: https://ftvdb.com/echo/firmware/com.amazon.brownie.android.os/799f78eebae48b3002cc92299861a88d-13323246980-fire-os-6-5-7-5-ns6575-8349-2026-10-27/
  - CDN: update-kindle-brownie_mt8512_nand-NS6575_user_8349_0013323246980.bin
  - bytes: 128681684
  - sha256: 8e928cc7f1897642e2031078fd2ddb02d32b4799f6eb88a58d539360dacd59f5
- cannoli: https://ftvdb.com/echo/firmware/com.amazon.cannoli.android.os/0bf96b3cd8fca30fdd12f61208e44d76-13323246980-fire-os-6-5-7-5-ns6575-8349-2026-10-27/
  - CDN: update-kindle-cannoli-NS6575_user_8349_0013323246980.bin
  - bytes: 134910328
  - sha256: a55e7223383ec0c3987b0bcdda4105049a5433b11b1ef3d0053566b10f5996d9  <- coincide con el pin de cannoli-os-builder (a55e7223…f5996d9). Verificado.
- Formato: ZIP con payload.bin (OTA Android, magic CrAU, version 2). Extraído con payload_dumper.

## Inventario de particiones
brownie: boot 11.161.600 · system 124.944.384 · uboot 970.752 · tee1 512.000 · tee2 512.000 · brhgptlk_0..3 237.568 c/u · reserve_0..2 4.096 c/u
cannoli: boot 10.072.064 · system 131.088.384 · uboot 991.232 · tee1 647.168 · tee2 647.168 · mcupm 122.880 · scp 1.028.096 · brhgptlk_0..3 249.856 c/u · reserve_0..2 4.096 c/u

Mismo esquema de particiones. brownie NO trae scp/mcupm (chips distintos). Ambos traen brhgptlk_0..3 (BL2/LK) y uboot.

## Bootloaders
- brownie uboot.img sha256 f36461be…62c78, 970.752 B
  - "U-Boot 2019.04-g0a0a16d (Jul 25 2024 - 07:01:34 +0000)"
  - ruta de build: /mnt/build/workspace/FOS6-mt8512-mt8519-nightly-build-low-level-images/...
- cannoli uboot.img sha256 1cb2c2ee…0daa6, 991.232 B
  - "U-Boot 2019.04-g71f44a240c (Apr 07 2026 - 03:27:31 +0000)"
  - ruta de build: fireos-mt8519-build-low-level-images-MULTI/...
- Misma base U-Boot 2019.04. Árbol de build de brownie nombrado mt8512-mt8519 → un solo árbol para ambos SoC.
- 4.189 cadenas únicas comunes de ~4.5k (93 %).
- Ambos uboot.img empiezan por FDT magic 0xD00DFEED: son FIT.

## CVE-2026-46728 — presencia del código vulnerable
Cadenas idénticas en AMBOS uboot:
  hashed-nodes
  Can't get hashed-nodes property
  hashed-nodes property must be null-terminated
  Failed to verify required signature '%s'
  Unable to verify required signature
  amzn_verify_code_internal / amzn_verify_unlock / amzn_verify_onetime_unlock_code
  fdt checksign [<addr>] - check FIT signature
→ fit_config_check_sig() con lectura de hashed-nodes del FIT no firmado: PRESENTE en brownie.

## Kernel
boot.img = FIT firmado (sha256,rsa2048, clave fireos-production) con un config por revisión de placa.
brownie: amzn,brownie-mt8512-nand-{proto,hvt,hvt-doe,dvt,dvt-no-delay,evt,evt-delay,pvt,mp} y variantes mt8512-emmc / mt8518-emmc + configs -recovery.
cannoli: cannoli-{hvt,dvt,evt,pvt}-{aluminum,plastic} + -recovery, conf-1.

## Veredicto
1. El fallo que usaron para el Dot 5 ESTÁ en el Dot 4. No es "parecido": están las mismas cadenas y las mismas funciones de verificación de Amazon.
2. El mecanismo (mover kernel-1 a un subnodo archive/, repuntar hashed-nodes, dejar intacto el flujo firmado) depende del formato FIT, no del SoC. Estructuralmente aplicable a brownie, incluidos sus configs -recovery.
3. Desconocido y bloqueante: el PRELOADER no va en la OTA. La puerta del Dot 5 es que su preloader expone USB serie 0E8D:2000 y acepta D7 (upload) / D5 (jump) sin exploit. Si el preloader del MT8512 hace lo mismo, la cadena se replica.
4. Segundo desconocido: la clave en BL2 (0x353E8 en cannoli) es por dispositivo; hay que localizarla en brhgptlk de brownie.

## Siguiente paso
Abrir el Dot 4, localizar pads USB (D+/D-, GND) en la placa, y ver si al arrancar aparece 0E8D:2000 en lsusb. Eso decide todo. Después: portar shadow() de cannoli-os-builder a los FIT de brownie.
