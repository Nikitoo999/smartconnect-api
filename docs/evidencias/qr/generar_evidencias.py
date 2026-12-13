from pathlib import Path

import qrcode


SALIDA = Path(__file__).resolve().parent
CASOS = {
    "ejemplo-exitoso": "smartconnect-demo-exitoso-2026",
    "ejemplo-vencido": "smartconnect-demo-vencido-2026",
    "ejemplo-puerta-incorrecta": "smartconnect-demo-puerta-incorrecta-2026",
    "ejemplo-reuso": "smartconnect-demo-reuso-2026",
}


def main():
    for nombre, codigo in CASOS.items():
        imagen = qrcode.make(codigo)
        imagen.save(SALIDA / f"{nombre}.png")


if __name__ == "__main__":
    main()
