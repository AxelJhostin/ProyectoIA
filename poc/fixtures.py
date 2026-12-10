"""Regenera únicamente los dos PDF sintéticos de la PoC."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PAGES = {
    "A": [
        ("Registro de solicitudes", [
            "La recepción de solicitudes se realiza en la mesa Mirlo.",
            "La confirmación de registro se entrega en un sobre verde.",
        ]),
        ("Plazo de entrega", [
            "En el ciclo Níspero, el plazo ordinario de entrega es de 17 días hábiles.",
            "El cómputo comienza el día posterior al registro.",
        ]),
        ("Custodia de expedientes", [
            "Los expedientes cerrados se guardan en el armario Fresno.",
            "La persona responsable anota la fecha de archivo en el registro.",
        ]),
    ],
    "B": [
        ("Recogida de material", [
            "Para retirar el material se presenta el comprobante de registro.",
            "El punto de recogida es la sala Junco.",
        ]),
        ("Plazo de entrega", [
            "En el ciclo Níspero, el plazo ordinario de entrega es de 23 días hábiles.",
            "El cómputo comienza el día posterior al registro.",
        ]),
        ("Identificación de devoluciones", [
            "La clave de devolución es ZAFIRO-482.",
            "La clave debe figurar junto a la fecha de recepción del material.",
        ]),
    ],
}


def main():
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen.canvas import Canvas

    directory = ROOT / "pdf"
    directory.mkdir(exist_ok=True)
    for doc, pages in PAGES.items():
        canvas = Canvas(str(directory / f"circular-{doc}.pdf"), pagesize=A4, invariant=1)
        canvas.setTitle(f"Circular {doc} del ciclo Níspero")
        for page, (title, lines) in enumerate(pages, 1):
            canvas.setFillColor(HexColor("#21544f"))
            canvas.setFont("Helvetica-Bold", 12)
            canvas.drawString(52, 775, f"Circular {doc}   /   Ciclo Níspero")
            canvas.setFillColor(HexColor("#172623"))
            canvas.setFont("Helvetica-Bold", 22)
            canvas.drawString(52, 710, title)
            canvas.setFont("Helvetica", 12)
            for line_no, line in enumerate(lines):
                canvas.drawString(52, 656 - 23 * line_no, line)
            canvas.setFont("Helvetica", 10)
            canvas.drawString(52, 56, "Documento sintético para pruebas de consulta")
            canvas.drawRightString(540, 56, f"Folio {page + 40}")
            canvas.showPage()
        canvas.save()


if __name__ == "__main__":
    main()
