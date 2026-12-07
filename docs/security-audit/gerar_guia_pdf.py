# -*- coding: utf-8 -*-
"""Converte guia-de-correcao.md em guia-de-correcao.pdf (A4, pt-BR), no mesmo estilo do relatório.

Uso (mesmo ambiente isolado do relatório):
    .venv-audit/Scripts/python gerar_guia_pdf.py
"""
import os
import re
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (CondPageBreak, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle, XPreformatted)

import dados_auditoria as D
import gerar_relatorio as R   # reaproveita fontes, cores e estilos (a geração só ocorre em R.build())

HERE = os.path.dirname(os.path.abspath(__file__))
MD_PATH = os.path.join(HERE, "guia-de-correcao.md")
PDF_PATH = os.path.join(HERE, "guia-de-correcao.pdf")
TITULO = f"Guia de correção das vulnerabilidades — {D.PROJETO}"

S_QUOTE = R.st("quote", fontSize=8.6, leading=12, textColor=colors.HexColor("#5B4A00"))


# ------------------------------------------------------------------ inline ---
def md_inline(text):
    """Markdown inline -> markup do reportlab (código, negrito, links, escapes)."""
    out, bold = [], False
    text = re.sub(r"\[(`[^`]+`)\]\([^)]+\)", r"\1", text)      # link cujo texto é código: mantém só o código
    for i, seg in enumerate(re.split(r"(`[^`]+`)", text)):
        if i % 2 == 1:
            cod = seg[1:-1].replace("\\|", "|")
            out.append(f'<font name="DVM" size="7.6" backColor="#F1F5F9">{escape(cod)}</font>')
            continue
        s = escape(seg)
        s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r'<font color="#0F4C81"><u>\1</u></font>', s)
        buf = []
        for j, parte in enumerate(s.split("**")):     # negrito pode envolver trechos de código
            if j > 0:
                bold = not bold
                buf.append("<b>" if bold else "</b>")
            parte = parte.replace("\\*", "\x00")
            parte = re.sub(r"(?<![\w*])\*([^*\s][^*]*?)\*(?![\w*])", r"<i>\1</i>", parte)
            buf.append(parte.replace("\x00", "*").replace("\\|", "|"))
        out.append("".join(buf))
    if bold:
        out.append("</b>")
    return "".join(out)


def plain(text):
    return re.sub(r"[`*]|\[([^\]]+)\]\([^)]+\)", lambda m: m.group(1) or "", text)


def P(text, style=R.S_BODY):
    return Paragraph(md_inline(text), style)


# ------------------------------------------------------------------- tabelas ---
def split_row(line):
    cells = re.split(r"(?<!\\)\|", line.strip())
    return [c.strip() for c in cells[1:-1]]


def make_table(lines):
    rows = [split_row(l) for l in lines if not re.match(r"^\|\s*:?-{2,}", l)]
    ncol = len(rows[0])
    rows = [r + [""] * (ncol - len(r)) for r in rows]
    S = R.st("tc", fontSize=7.8, leading=10.6)
    SH = R.st("th", fontSize=7.8, leading=10.6, fontName="DV-B")
    data = [[Paragraph(md_inline(c), SH if ri == 0 else S) for c in r] for ri, r in enumerate(rows)]
    weights = []
    for c in range(ncol):
        longest = max(len(plain(r[c])) for r in rows)
        weights.append(max(7, min(longest, 62)) ** 0.85)
    total = sum(weights)
    widths = [max(1.5 * cm, 17 * cm * w / total) for w in weights]
    k = 17 * cm / sum(widths)
    widths = [w * k for w in widths]
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), R.C_SOFT), ("GRID", (0, 0), (-1, -1), 0.4, R.C_LINE),
                           ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5), ("LEFTPADDING", (0, 0), (-1, -1), 4),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 4)]))
    return [t, Spacer(1, 8)]


# ------------------------------------------------------------- canvas/rodapé ---
class GuiaCanvas(rl_canvas.Canvas):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._saved = []

    def showPage(self):
        self._saved.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._saved)
        for state in self._saved:
            self.__dict__.update(state)
            w, h = A4
            self.saveState()
            self.setStrokeColor(R.C_LINE)
            self.setLineWidth(0.5)
            self.line(2 * cm, h - 1.45 * cm, w - 2 * cm, h - 1.45 * cm)
            self.line(2 * cm, 1.5 * cm, w - 2 * cm, 1.5 * cm)
            self.setFont("DV", 7.4)
            self.setFillColor(R.C_MUTED)
            self.drawString(2 * cm, h - 1.2 * cm, TITULO)
            self.drawRightString(w - 2 * cm, h - 1.2 * cm, D.DATA_AUDITORIA)
            self.drawString(2 * cm, 1.05 * cm, "Documento confidencial — contém detalhes de vulnerabilidades")
            self.drawRightString(w - 2 * cm, 1.05 * cm, f"Página {self._pageNumber} de {total}")
            self.restoreState()
            super().showPage()
        super().save()


# --------------------------------------------------------------------- parser ---
BLOCK_START = re.compile(r"^(```|#{1,6} |\||>|---+$|\s*([-*]|\d+\.) )")
LIST_ITEM = re.compile(r"^(\s*)([-*]|\d+\.)\s+(.*)$")


def convert(md):
    lines = md.split("\n")
    story, i, n = [], 0, len(lines)
    while i < n:
        line = lines[i]
        if line.startswith("```"):
            i += 1
            buf = []
            while i < n and not lines[i].startswith("```"):
                buf.append(lines[i])
                i += 1
            i += 1
            story.append(R.code_box("\n".join(buf), width=100))
            continue
        if not line.strip():
            i += 1
            continue
        if re.match(r"^---+$", line):
            story.append(Spacer(1, 4))
            i += 1
            continue
        m = re.match(r"^(#{1,6}) (.*)$", line)
        if m:
            nivel, txt = len(m.group(1)), m.group(2)
            if nivel == 1:
                band = Table([[Paragraph('<font color="white"><b>GUIA DE CORREÇÃO · SEGURANÇA</b></font>',
                                         ParagraphStyle("b", fontName="DV-B", fontSize=8.5, leading=11))]],
                             colWidths=[17 * cm], rowHeights=[0.8 * cm])
                band.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), R.C_PRIMARY),
                                          ("LEFTPADDING", (0, 0), (-1, -1), 10), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
                story += [band, Spacer(1, 14),
                          Paragraph(escape(txt), ParagraphStyle("t", fontName="DV-B", fontSize=21, leading=26, textColor=R.C_PRIMARY)),
                          Spacer(1, 4),
                          Paragraph(f"{D.DATA_AUDITORIA} · versão auditada {escape(D.COMMIT)}", R.S_CAP), Spacer(1, 10)]
            elif nivel == 2:
                story += [CondPageBreak(5 * cm), Paragraph(md_inline(txt), R.S_H1),
                          Table([[""]], colWidths=[17 * cm], rowHeights=[1.5],
                                style=TableStyle([("BACKGROUND", (0, 0), (-1, -1), R.C_PRIMARY)])), Spacer(1, 6)]
            elif nivel == 3:
                story += [CondPageBreak(3.5 * cm), Paragraph(md_inline(txt), R.S_H2)]
            else:
                story.append(Paragraph(md_inline(txt), R.S_H3))
            i += 1
            continue
        if line.startswith("|"):
            buf = []
            while i < n and lines[i].startswith("|"):
                buf.append(lines[i])
                i += 1
            story += make_table(buf)
            continue
        if line.startswith(">"):
            buf = []
            while i < n and lines[i].startswith(">"):
                buf.append(lines[i].lstrip("> ").rstrip())
                i += 1
            box = Table([[Paragraph(md_inline(" ".join(buf)), S_QUOTE)]], colWidths=[17 * cm])
            box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FFFBEB")),
                                     ("LINEBEFORE", (0, 0), (0, -1), 2.5, colors.HexColor("#D97706")),
                                     ("LEFTPADDING", (0, 0), (-1, -1), 9), ("TOPPADDING", (0, 0), (-1, -1), 6),
                                     ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
            story += [box, Spacer(1, 8)]
            continue
        lm = LIST_ITEM.match(line)
        if lm:
            while i < n:
                lm = LIST_ITEM.match(lines[i])
                if not lm:
                    break
                indent, marca, txt = len(lm.group(1)), lm.group(2), lm.group(3)
                i += 1
                while (i < n and lines[i].strip() and lines[i].startswith("  ") and not LIST_ITEM.match(lines[i])
                       and not lines[i].lstrip().startswith("```")):
                    txt += " " + lines[i].strip()
                    i += 1
                box = None
                if txt.startswith("[ ] ") or txt.startswith("[x] "):
                    box = "☐" if txt.startswith("[ ] ") else "☑"
                    txt = txt[4:]
                bullet = box or ("•" if marca in "-*" else marca)
                st = ParagraphStyle("li", parent=R.S_BULLET, leftIndent=14 + indent * 4, bulletIndent=2 + indent * 4,
                                    bulletFontName="DV")
                story.append(Paragraph(md_inline(txt), st, bulletText=bullet))
                while i < n and lines[i].startswith("   ") and lines[i].strip() and not LIST_ITEM.match(lines[i]):
                    if lines[i].lstrip().startswith("```"):          # bloco de código dentro do item
                        i += 1
                        cod = []
                        while i < n and not lines[i].lstrip().startswith("```"):
                            cod.append(lines[i][3:] if lines[i].startswith("   ") else lines[i].lstrip())
                            i += 1
                        i += 1
                        story.append(R.code_box("\n".join(cod), width=94))
                    else:                                             # parágrafo indentado dentro do item
                        partes = []
                        while (i < n and lines[i].strip() and lines[i].startswith("   ")
                               and not lines[i].lstrip().startswith("```") and not LIST_ITEM.match(lines[i])):
                            partes.append(lines[i].strip())
                            i += 1
                        story.append(Paragraph(md_inline(" ".join(partes)),
                                               ParagraphStyle("lp", parent=R.S_BODY, leftIndent=14)))
                if i < n and not lines[i].strip():
                    j = i
                    while j < n and not lines[j].strip():
                        j += 1
                    if j < n and LIST_ITEM.match(lines[j]) and not lines[j].startswith("- ["):
                        i = j          # lista com itens separados por linha em branco
                        continue
                    break
            story.append(Spacer(1, 4))
            continue
        buf = [line.strip()]
        i += 1
        while i < n and lines[i].strip() and not BLOCK_START.match(lines[i]):
            buf.append(lines[i].strip())
            i += 1
        story.append(P(" ".join(buf)))
    return story


def build():
    with open(MD_PATH, encoding="utf-8") as f:
        md = f.read()
    doc = SimpleDocTemplate(PDF_PATH, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm,
                            bottomMargin=2 * cm, title=TITULO, author="Auditoria de segurança",
                            subject="Guia de correção das vulnerabilidades")
    doc.build(convert(md), canvasmaker=GuiaCanvas)
    print("PDF:", PDF_PATH)


if __name__ == "__main__":
    build()
