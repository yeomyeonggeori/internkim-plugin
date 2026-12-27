from __future__ import annotations

from pathlib import Path


WIDTH, HEIGHT = 300, 400
ON_THE_PAGE = "BT /F1 12 Tf 40 200 Td (first line) Tj ET"
OFF_THE_BOTTOM = "BT /F1 12 Tf 40 200 Td (first line) Tj ET BT /F1 12 Tf 40 -20 Td (last line) Tj ET"
OVER_ANOTHER = "BT /F1 12 Tf 40 200 Td (first line) Tj ET BT /F1 12 Tf 60 203 Td (footer) Tj ET"
OFF_THE_RIGHT = f"40 200 {WIDTH - 20} 1 re f"
FULL_BLEED = f"-10 300 {WIDTH + 20} 110 re f"


def write_pdf(path: Path, *pages: str) -> None:
    kids = " ".join(f"{4 + 2 * index} 0 R" for index in range(len(pages)))
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>", "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    for index, content in enumerate(pages):
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {WIDTH} {HEIGHT}] /Resources << /Font << /F1 3 0 R >> >> /Contents {5 + 2 * index} 0 R >>")
        objects.append(f"<< /Length {len(content)} >>\nstream\n{content}\nendstream")
    body, offsets = "%PDF-1.4\n", []
    for number, document in enumerate(objects, start=1):
        offsets.append(len(body))
        body += f"{number} 0 obj\n{document}\nendobj\n"
    entries = "".join(f"{offset:010d} 00000 n \n" for offset in offsets)
    trailer = f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n{entries}trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{len(body)}\n%%EOF\n"
    path.write_bytes((body + trailer).encode("latin-1"))
