"""Genera assets/icono.png (512) y assets/icono.ico (16-256) con Pillow."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

S = 1024  # se dibuja grande y se achica para que quede suave
RAIZ = Path(__file__).resolve().parent.parent
A, B = (124, 77, 255), (255, 79, 163)  # violeta -> rosa


def degradado(w, h):
    img = Image.new("RGB", (w, h))
    px = img.load()
    for y in range(h):
        for x in range(w):
            t = (x + y) / (w + h - 2)
            px[x, y] = tuple(int(A[i] + (B[i] - A[i]) * t) for i in range(3))
    return img


def main():
    base = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    m = 56
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle((m, m, S - m, S - m), radius=230, fill=255)
    # sombra
    sombra = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(sombra).rounded_rectangle((m, m + 24, S - m, S - m + 24), radius=230, fill=(20, 0, 40, 140))
    base.alpha_composite(sombra.filter(ImageFilter.GaussianBlur(24)))
    fondo = degradado(S // 4, S // 4).resize((S, S), Image.BICUBIC).convert("RGBA")
    fondo.putalpha(mask)
    base.alpha_composite(fondo)
    # brillo superior
    brillo = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(brillo).ellipse((-300, -700, S + 300, 380), fill=(255, 255, 255, 46))
    brillo = brillo.filter(ImageFilter.GaussianBlur(90))
    brillo.putalpha(Image.composite(brillo.getchannel("A"), Image.new("L", (S, S), 0), mask))
    base.alpha_composite(brillo)

    d = ImageDraw.Draw(base)
    blanco = (255, 255, 255, 255)
    # doble corchea
    d.ellipse((250, 560, 430, 700), fill=blanco)          # cabeza izq
    d.ellipse((560, 500, 740, 640), fill=blanco)          # cabeza der
    d.rectangle((388, 290, 430, 640), fill=blanco)        # plica izq
    d.rectangle((698, 230, 740, 580), fill=blanco)        # plica der
    d.polygon([(388, 290), (740, 230), (740, 330), (388, 390)], fill=blanco)  # barra
    # flecha de descarga abajo a la derecha
    cx, cy = 760, 790
    d.ellipse((cx - 120, cy - 120, cx + 120, cy + 120), fill=(30, 10, 60, 235))
    d.rectangle((cx - 22, cy - 70, cx + 22, cy + 20), fill=blanco)
    d.polygon([(cx - 62, cy + 2), (cx + 62, cy + 2), (cx, cy + 70)], fill=blanco)

    out = RAIZ / "assets"
    out.mkdir(exist_ok=True)
    base.resize((512, 512), Image.LANCZOS).save(out / "icono.png")
    base.resize((256, 256), Image.LANCZOS).save(
        out / "icono.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("ok")


if __name__ == "__main__":
    main()
