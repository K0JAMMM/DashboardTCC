# -*- coding: utf-8 -*-
"""Gera o relatório de auditoria de segurança em PDF (A4, pt-BR) e o arquivo issues-github.md.

Uso (ambiente isolado, sem instalar nada globalmente):
    python -m venv .venv-audit
    .venv-audit/Scripts/pip install -r requirements.txt     (Windows)
    .venv-audit/Scripts/python gerar_relatorio.py

Os dados ficam em dados_auditoria.py (achados, pontos fortes, issues).
"""
import io
import os
import re
import textwrap
from xml.sax.saxutils import escape

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (CondPageBreak, Image, KeepTogether, PageBreak, Paragraph,
                                SimpleDocTemplate, Spacer, Table, TableStyle, XPreformatted)
from reportlab.lib.fonts import addMapping

import dados_auditoria as D

HERE = os.path.dirname(os.path.abspath(__file__))
PDF_PATH = os.path.join(HERE, "relatorio-auditoria-seguranca.pdf")
MD_PATH = os.path.join(HERE, "issues-github.md")
TITULO = f"Relatório de Auditoria de Segurança — {D.PROJETO}"

# ---------------------------------------------------------------- fontes ---
_ttf = os.path.join(matplotlib.get_data_path(), "fonts", "ttf")
for name, f in [("DV", "DejaVuSans.ttf"), ("DV-B", "DejaVuSans-Bold.ttf"), ("DV-I", "DejaVuSans-Oblique.ttf"),
                ("DV-BI", "DejaVuSans-BoldOblique.ttf"), ("DVM", "DejaVuSansMono.ttf"),
                ("DVM-B", "DejaVuSansMono-Bold.ttf")]:
    pdfmetrics.registerFont(TTFont(name, os.path.join(_ttf, f)))
addMapping("DV", 0, 0, "DV"); addMapping("DV", 1, 0, "DV-B")
addMapping("DV", 0, 1, "DV-I"); addMapping("DV", 1, 1, "DV-BI")
addMapping("DVM", 0, 0, "DVM"); addMapping("DVM", 1, 0, "DVM-B")
addMapping("DVM", 0, 1, "DVM"); addMapping("DVM", 1, 1, "DVM-B")

C_TEXT = colors.HexColor("#1F2937")
C_MUTED = colors.HexColor("#6B7280")
C_PRIMARY = colors.HexColor("#0F4C81")
C_LINE = colors.HexColor("#D1D5DB")
C_SOFT = colors.HexColor("#F3F4F6")
C_CODE = colors.HexColor("#F8FAFC")
SEVC = {k: colors.HexColor(v) for k, v in D.SEV_COR.items()}
C_FORTE = colors.HexColor(D.COR_FORTE)

# --------------------------------------------------------------- estilos ---
def st(name, **kw):
    base = dict(fontName="DV", fontSize=9, leading=12.6, textColor=C_TEXT, spaceAfter=0)
    base.update(kw)
    return ParagraphStyle(name, **base)

S_BODY = st("body", spaceAfter=4)
S_SMALL = st("small", fontSize=8, leading=11)
S_CELL = st("cell", fontSize=8, leading=11)
S_CELLB = st("cellb", fontSize=8.4, leading=11.4, fontName="DV-B")
S_MONO_CELL = st("monocell", fontName="DVM", fontSize=6.6, leading=8.6)
S_H1 = st("h1", fontName="DV-B", fontSize=16, leading=20, textColor=C_PRIMARY, spaceBefore=4, spaceAfter=8)
S_H2 = st("h2", fontName="DV-B", fontSize=11.5, leading=15, textColor=C_PRIMARY, spaceBefore=10, spaceAfter=5, keepWithNext=1)
S_H3 = st("h3", fontName="DV-B", fontSize=9.6, leading=13, spaceBefore=8, spaceAfter=3, keepWithNext=1)
S_CAP = st("cap", fontSize=7.6, leading=10, textColor=C_MUTED)
S_BULLET = st("bullet", leftIndent=12, bulletIndent=2, spaceAfter=2.5)
S_CODE = ParagraphStyle("code", fontName="DVM", fontSize=7, leading=9.2, textColor=C_TEXT,
                        backColor=C_CODE, borderColor=C_LINE, borderWidth=0.5, borderPadding=(4, 5, 4, 5),
                        leftIndent=6, rightIndent=6, spaceBefore=3, spaceAfter=9)
S_ISSUE = ParagraphStyle("issue", parent=S_CODE, fontSize=6.9, leading=8.9, backColor=colors.HexColor("#FFFFFF"),
                         borderColor=C_PRIMARY, borderWidth=0.8, spaceBefore=4, spaceAfter=12)


def inline(text):
    """Escapa XML e converte `codigo` em mono."""
    t = escape(text)
    return re.sub(r"`([^`]+)`", r'<font name="DVM" size="7.6">\1</font>', t)


def P(text, style=S_BODY):
    return Paragraph(inline(text), style)


def wrap_code(text, width):
    out = []
    for line in text.split("\n"):
        if len(line) <= width:
            out.append(line)
            continue
        indent = len(line) - len(line.lstrip())
        out.extend(textwrap.wrap(line, width, subsequent_indent=" " * (indent + 4), break_long_words=True,
                                 replace_whitespace=False, drop_whitespace=False) or [""])
    return "\n".join(out)


def wrap_path(f, width=33):
    """Quebra 'caminho:linhas' após uma barra, sem cortar números; devolve markup com <br/>."""
    parts = []
    while len(f) > width:
        i = f.rfind("/", 0, width)
        if i <= 0:
            break
        parts.append(f[:i + 1])
        f = f[i + 1:]
    parts.append(f)
    return "<br/>".join(escape(x) for x in parts)


def code_box(text, style=S_CODE, width=98):
    return XPreformatted(escape(wrap_code(text, width)), style)


def chip(sev, w=2.1 * cm):
    p = Paragraph(f'<font color="white"><b>{sev.upper()}</b></font>',
                  ParagraphStyle("chip", fontName="DV-B", fontSize=6.4, leading=8.5, alignment=TA_CENTER))
    t = Table([[p]], colWidths=[w], rowHeights=[0.52 * cm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), SEVC[sev]), ("ROUNDEDCORNERS", [4, 4, 4, 4]),
                           ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 2),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 2), ("TOPPADDING", (0, 0), (-1, -1), 0),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
    return t


def forte_chip(w=2.1 * cm):
    p = Paragraph('<font color="white"><b>FORTE</b></font>',
                  ParagraphStyle("chipf", fontName="DV-B", fontSize=6.8, leading=8.5, alignment=TA_CENTER))
    t = Table([[p]], colWidths=[w], rowHeights=[0.52 * cm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), C_FORTE), ("ROUNDEDCORNERS", [4, 4, 4, 4]),
                           ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 2),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 2), ("TOPPADDING", (0, 0), (-1, -1), 0),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
    return t


def h1(text):
    return [Paragraph(escape(text), S_H1),
            Table([[""]], colWidths=[17 * cm], rowHeights=[1.5],
                  style=TableStyle([("BACKGROUND", (0, 0), (-1, -1), C_PRIMARY)])),
            Spacer(1, 8)]


def bullet(text, style=S_BULLET, bt="•"):
    return Paragraph(inline(text), style, bulletText=bt)


# ------------------------------------------------------- cabeçalho/rodapé ---
class NumberedCanvas(rl_canvas.Canvas):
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
            self._decor(total)
            super().showPage()
        super().save()

    def _decor(self, total):
        n = self._pageNumber
        if n == 1:
            return
        w, h = A4
        self.saveState()
        self.setStrokeColor(C_LINE)
        self.setLineWidth(0.5)
        self.line(2 * cm, h - 1.45 * cm, w - 2 * cm, h - 1.45 * cm)
        self.line(2 * cm, 1.5 * cm, w - 2 * cm, 1.5 * cm)
        self.setFont("DV", 7.4)
        self.setFillColor(C_MUTED)
        self.drawString(2 * cm, h - 1.2 * cm, TITULO)
        self.drawRightString(w - 2 * cm, h - 1.2 * cm, D.DATA_AUDITORIA)
        self.drawString(2 * cm, 1.05 * cm, "Documento confidencial — contém detalhes de vulnerabilidades")
        self.drawRightString(w - 2 * cm, 1.05 * cm, f"Página {n} de {total}")
        self.restoreState()


# ---------------------------------------------------------------- gráficos ---
def chart_donut(contagem):
    labels = [s for s in D.SEV if contagem[s]]
    vals = [contagem[s] for s in labels]
    fig, ax = plt.subplots(figsize=(3.3, 3.3), dpi=220)
    ax.pie(vals, colors=[D.SEV_COR[s] for s in labels], startangle=90, counterclock=False,
           wedgeprops=dict(width=0.38, edgecolor="white", linewidth=2))
    ax.text(0, 0.08, str(sum(vals)), ha="center", va="center", fontsize=26, fontweight="bold", color="#1F2937")
    ax.text(0, -0.2, "achados", ha="center", va="center", fontsize=9, color="#6B7280")
    ax.set_aspect("equal")
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight", transparent=False, facecolor="white")
    plt.close(fig)
    buf.seek(0)
    return buf


def chart_bars():
    cats = list(D.CATEGORIAS.keys())
    curtos = ["1 Banco sem\ntranca", "2 Permissão\nno navegador", "3 IDOR", "4 Chaves\nexpostas", "5 Inputs\n(XSS)",
              "6 Comple-\nmentar"]
    fig, ax = plt.subplots(figsize=(7.3, 3.2), dpi=220)
    width = 0.34
    for i, c in enumerate(cats):
        bottom = 0
        for s in D.SEV:
            n = sum(1 for a in D.ACHADOS if a["cat"] == c and a["sev"] == s)
            if n:
                ax.bar(i - width / 2 - 0.01, n, width, bottom=bottom, color=D.SEV_COR[s], edgecolor="white", linewidth=1)
                ax.text(i - width / 2 - 0.01, bottom + n / 2, str(n), ha="center", va="center", color="white",
                        fontsize=8, fontweight="bold")
                bottom += n
        f = sum(1 for x in D.FORTES if x["cat"] == c)
        if f:
            ax.bar(i + width / 2 + 0.01, f, width, color=D.COR_FORTE, edgecolor="white", linewidth=1)
            ax.text(i + width / 2 + 0.01, f / 2, str(f), ha="center", va="center", color="white", fontsize=8,
                    fontweight="bold")
    ax.set_xticks(range(len(cats)))
    ax.set_xticklabels(curtos, fontsize=7.4, color="#374151")
    ax.set_ylabel("Quantidade", fontsize=8, color="#6B7280")
    ax.tick_params(axis="y", labelsize=7.5, colors="#6B7280")
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color("#D1D5DB")
    ax.yaxis.get_major_locator().set_params(integer=True)
    from matplotlib.patches import Patch
    handles = [Patch(color=D.SEV_COR[s], label=s) for s in D.SEV] + [Patch(color=D.COR_FORTE, label="Ponto forte")]
    ax.legend(handles=handles, fontsize=7, ncol=6, frameon=False, loc="upper center", bbox_to_anchor=(0.5, 1.16))
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight", facecolor="white")
    plt.close(fig)
    buf.seek(0)
    return buf


# ------------------------------------------------------------------ issues ---
def issue_md(n, it):
    L = [f"--- ISSUE {n} ---", "", f"**Título:** {it['titulo']}", "",
         f"**Labels sugeridas:** `security`, `severity: {it['sev']}`", "",
         f"**Achados cobertos:** {', '.join(it['cobre'])}", "",
         "## Descrição do problema", "", it["descricao"], "", "## Evidência", ""]
    for loc, lang, code in it["evidencias"]:
        L += [f"- `{loc}`", "", f"```{lang}", code, "```", ""]
    L += ["## Impacto", "", it["impacto"], "", "## Sugestão de correção", ""]
    L += [f"{i}. {c}" for i, c in enumerate(it["correcao"], 1)]
    L += ["", "## Critérios de aceite", ""]
    L += [f"- [ ] {c}" for c in it["criterios"]]
    L += ["", f"--- FIM ISSUE {n} ---"]
    return "\n".join(L)


def wrap_md(md, width=100):
    out, in_code = [], False
    for line in md.split("\n"):
        if line.startswith("```"):
            in_code = not in_code
            out.append(line)
            continue
        if in_code or not line.strip():
            out.append(wrap_code(line, width) if in_code else line)
            continue
        m = re.match(r"^(\s*(?:- \[ \] |- |\d+\. ))", line)
        hang = " " * len(m.group(1)) if m else ""
        out.append(textwrap.fill(line, width, subsequent_indent=hang, break_long_words=True,
                                 break_on_hyphens=False))
    return "\n".join(out)


# --------------------------------------------------------------- documento ---
def build():
    contagem = {s: sum(1 for a in D.ACHADOS if a["sev"] == s) for s in D.SEV}
    total = len(D.ACHADOS)
    story = []

    # ------------------------------------------------------------- CAPA ---
    band = Table([[Paragraph('<font color="white" size="9"><b>AUDITORIA DE SEGURANÇA · CÓDIGO-FONTE</b></font>',
                             ParagraphStyle("b", fontName="DV-B", fontSize=9, leading=12))]],
                 colWidths=[17 * cm], rowHeights=[0.9 * cm])
    band.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), C_PRIMARY), ("LEFTPADDING", (0, 0), (-1, -1), 12),
                              ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    story += [band, Spacer(1, 2.2 * cm),
              Paragraph("Relatório de Auditoria de Segurança", ParagraphStyle(
                  "t1", fontName="DV-B", fontSize=27, leading=32, textColor=C_PRIMARY)),
              Paragraph(f"— {escape(D.PROJETO)}", ParagraphStyle(
                  "t2", fontName="DV-B", fontSize=17, leading=22, textColor=C_TEXT, spaceBefore=4)),
              Spacer(1, 0.8 * cm)]
    meta = [
        ["Data da auditoria", D.DATA_AUDITORIA],
        ["Versão auditada", D.COMMIT],
        ["Escopo", "Backend Node/Express + SQLite (backend/), frontend React/Vite (src/), documentação (docs/, "
                   "READMEs), configuração (.env*, .gitignore, package*.json, vite.config.js) e histórico git "
                   "completo. Não há arquivos de deploy (Docker/CI/Helm/Terraform)."],
        ["Categorias", "1 Banco sem tranca · 2 Permissão definida no navegador · 3 IDOR · 4 Chaves expostas · "
                       "5 Inputs sem tratamento (XSS)"],
    ]
    mt = Table([[Paragraph(f"<b>{escape(k)}</b>", S_CELL), Paragraph(escape(v), S_CELL)] for k, v in meta],
               colWidths=[3.6 * cm, 13.4 * cm])
    mt.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.4, C_LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                            ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    story += [mt, Spacer(1, 0.9 * cm)]

    story.append(Paragraph("Nota metodológica", S_H2))
    story.append(P("A stack foi detectada antes da auditoria e cada categoria foi mapeada para o seu equivalente "
                   "real, em vez de forçar achados de outras tecnologias. Somente achados verificados no código "
                   "real são reportados; os marcados como “dinâmica” foram reproduzidos contra uma cópia efêmera "
                   "do backend (porta isolada, banco SQLite temporário, ntfy desligado e MQTT apontando para "
                   "endereço inexistente): nenhum dado real foi alterado e nenhum serviço de terceiros foi "
                   "contatado.", S_BODY))
    stk = Table([[Paragraph(f"<b>{escape(k)}</b>", S_CELL), Paragraph(escape(v), S_CELL)] for k, v in D.STACK],
                colWidths=[4.0 * cm, 13.0 * cm])
    stk.setStyle(TableStyle([("BACKGROUND", (0, 0), (0, -1), C_SOFT), ("GRID", (0, 0), (-1, -1), 0.4, C_LINE),
                             ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                             ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5)]))
    story += [Paragraph("Stack detectada", S_H3), stk, PageBreak()]

    # ------------------------------------------------ MAPEAMENTO (pág 2) ---
    story += h1("Mapeamento das categorias para a stack")
    rows = [[Paragraph("<b>Categoria</b>", S_CELL), Paragraph("<b>Equivalente na stack detectada</b>", S_CELL),
             Paragraph("<b>Como foi auditado</b>", S_CELL)]]
    for cat, equiv, como in D.METODOLOGIA:
        rows.append([Paragraph(f"<b>{escape(cat)}</b>", S_CELL), Paragraph(escape(equiv), S_CELL),
                     Paragraph(escape(como), S_CELL)])
    mp = Table(rows, colWidths=[3.0 * cm, 8.4 * cm, 5.6 * cm], repeatRows=1)
    mp.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), C_SOFT), ("GRID", (0, 0), (-1, -1), 0.4, C_LINE),
                            ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 4),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    story += [mp, Spacer(1, 6), Paragraph("Limitações do escopo", S_H3)]
    story += [bullet(x) for x in D.LIMITACOES]
    story.append(PageBreak())

    # -------------------------------------------------- RESUMO EXECUTIVO ---
    story += h1("Resumo executivo")
    story.append(Paragraph(
        f"Foram identificados <b>{total} achados</b>: {contagem['Crítica']} crítica, {contagem['Alta']} altas, "
        f"{contagem['Média']} médias, {contagem['Baixa']} baixas e {contagem['Informativa']} informativa — além de "
        f"{len(D.FORTES)} pontos fortes verificados. A causa-raiz dominante é a <b>ausência total de "
        f"autenticação e autorização no backend</b>: como nenhuma rota exige credencial e o CORS é aberto (*), "
        f"quem alcança a porta 3001 — ou qualquer página web aberta por um operador — pode ler o estado, "
        f"comandar VAVs e climatizadores, forjar leituras de sensores e apagar a trilha de auditoria. Não há "
        f"segredos hardcoded reais nem sinks de XSS no frontend, e o acesso ao banco é parametrizado; os riscos "
        f"de segredo restringem-se a defaults públicos de MQTT/ntfy.sh.", S_BODY))

    kp = [[Paragraph("<b>Severidade</b>", S_CELL), Paragraph("<b>Qtde</b>", S_CELL)]]
    for s in D.SEV:
        kp.append([chip(s), Paragraph(f"<b>{contagem[s]}</b>", ParagraphStyle("k", fontName="DV-B", fontSize=11, leading=14))])
    kp.append([forte_chip(), Paragraph(f"<b>{len(D.FORTES)}</b>", ParagraphStyle("k2", fontName="DV-B", fontSize=11, leading=14))])
    kpt = Table(kp, colWidths=[2.6 * cm, 1.6 * cm])
    kpt.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.4, C_LINE), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                             ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    donut = Image(chart_donut(contagem), width=6.0 * cm, height=6.0 * cm)
    top = Table([[donut, kpt]], colWidths=[8.4 * cm, 8.6 * cm])
    top.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("ALIGN", (0, 0), (0, 0), "CENTER")]))
    story += [Spacer(1, 4), top, Paragraph("Achados por severidade (gráfico de rosca)", S_CAP), Spacer(1, 6)]
    bars = Image(chart_bars(), width=17 * cm, height=17 * cm * 3.2 / 7.3 * 1.08)
    story += [Paragraph("Achados e pontos fortes por categoria", S_H3), bars,
              Paragraph("Barras empilhadas: achados por severidade; barra verde: pontos fortes verificados na categoria.",
                        S_CAP)]
    story.append(PageBreak())

    # ---------------------------------------------- FORTES E FRACOS ---
    story += h1("Pontos fortes e pontos fracos")
    story.append(Paragraph("Pontos fortes (verificados)", S_H2))
    for s in D.FORTES:
        story.append(KeepTogether([Table(
            [[forte_chip(), [Paragraph(f"<b>{s['id']} — {escape(s['titulo'])}</b> "
                                       f"<font color='#6B7280'>(cat. {s['cat']})</font>", S_CELL),
                             Paragraph(inline(s["evidencia"]), S_CELL)]]],
            colWidths=[2.5 * cm, 14.5 * cm],
            style=TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.4, C_LINE),
                              ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))]))
    story.append(Paragraph("Pontos fracos (riscos centrais)", S_H2))
    fracos = [
        ("F-02 · F-01 · F-06", "Backend sem autenticação/autorização: controle e leitura do HVAC abertos a qualquer cliente."),
        ("F-03 · F-13", "CORS * e escuta em todas as interfaces: qualquer página web do operador vira vetor de ataque."),
        ("F-08 · F-09", "Sensores falsificáveis: REST anônimo e broker MQTT público com tópico previsível."),
        ("F-07", "Trilha de auditoria (base legal PMOC/NBR 7256) apagável e alarmes silenciáveis anonimamente."),
        ("F-04 · F-06", "Validações só no “caminho oficial” (UI/rotas dedicadas); o CRUD genérico as contorna."),
        ("F-09 · F-10", "Defaults públicos de MQTT/ntfy.sh, também no bundle, sem validação de startup."),
    ]
    for ids, txt in fracos:
        story.append(KeepTogether([Table(
            [[Paragraph(f"<b>{ids}</b>", ParagraphStyle("fi", fontName="DV-B", fontSize=7.6, leading=10,
                                                        textColor=SEVC['Alta'])), Paragraph(escape(txt), S_CELL)]],
            colWidths=[3.6 * cm, 13.4 * cm],
            style=TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.4, C_LINE),
                              ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))]))
    story.append(PageBreak())

    # ----------------------------------------------- ACHADOS POR CATEGORIA ---
    story += h1("Achados detalhados por categoria")
    aplic = {
        1: "Aplicabilidade: parcial. Não há RLS nem ORM; o mecanismo de isolamento procurado (middleware de "
           "tenant/dono, filtro por usuário, coluna de dono na DER) não existe. O sistema é single-tenant.",
        2: "Aplicabilidade: parcial. O frontend não tem gates de papel (isAdmin/role/canEdit = 0 ocorrências), "
           "então a categoria foi avaliada cruzando os controles de UI com a validação do servidor — e a "
           "própria ausência de autorização.",
        3: "Aplicabilidade: total. Todos os handlers com ID foram percorridos (tabela abaixo). Sem modelo de dono, "
           "nenhum verifica posse.",
        4: "Aplicabilidade: total, sem segredos reais encontrados. Achados restringem-se a defaults públicos "
           "que viram credencial real. Não há Docker/CI/Helm/Terraform.",
        5: "Aplicabilidade: frontend React e backend JSON. Nenhum sink de XSS encontrado; achados são de "
           "validação de entrada e CSV.",
        6: "Fora das 5 categorias, registrado por afetar a explorabilidade dos achados anteriores.",
    }
    for cat, (nome, sub) in D.CATEGORIAS.items():
        story.append(CondPageBreak(12 * cm))
        story.append(Paragraph(f"Categoria {cat} — {escape(nome)} <font size='9' color='#6B7280'>({escape(sub)})</font>", S_H2))
        story.append(P(aplic[cat], S_BODY))
        achs = [a for a in D.ACHADOS if a["cat"] == cat]
        if achs:
            hdr = [Paragraph("<b>Severidade</b>", S_CELL), Paragraph("<b>Arquivo:linha</b>", S_CELL),
                   Paragraph("<b>Descrição</b>", S_CELL)]
            rows = [hdr]
            for a in achs:
                arq = [Paragraph(wrap_path(f), S_MONO_CELL) for f in a["arquivos"]]
                desc = [Paragraph(f"{a['id']} — {escape(a['titulo'])}", S_CELLB), Spacer(1, 2),
                        Paragraph(inline(a["descricao"]), S_CELL), Spacer(1, 2),
                        Paragraph("<b>Explorabilidade:</b> " + inline(a["exploravel"]), S_CELL), Spacer(1, 2),
                        Paragraph("<b>Verificação:</b> " + inline(a["verificacao"]), S_CELL)]
                rows.append([chip(a["sev"]), arq, desc])
            t = Table(rows, colWidths=[2.5 * cm, 5.1 * cm, 9.4 * cm], repeatRows=1, splitByRow=1)
            t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), C_SOFT), ("GRID", (0, 0), (-1, -1), 0.4, C_LINE),
                                   ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 5),
                                   ("BOTTOMPADDING", (0, 0), (-1, -1), 5), ("LEFTPADDING", (0, 0), (-1, -1), 4),
                                   ("RIGHTPADDING", (0, 0), (-1, -1), 4)]))
            story.append(t)
            story.append(Paragraph("Trechos de evidência", S_H3))
            for a in achs:
                for loc, code in a["trechos"]:
                    story.append(KeepTogether([Paragraph(f"<b>{a['id']}</b> · <font name='DVM' size='7.4'>{escape(loc)}</font>", S_SMALL),
                                               code_box(code)]))
        else:
            story.append(P("Nenhum achado nesta categoria.", S_BODY))

        if cat == 3:
            story.append(CondPageBreak(9 * cm))
            story.append(Paragraph("Cobertura dos handlers de rota (49 registradas · 47 alcançáveis)", S_H3))
            hdr = ["Rota / handler", "Linha", "ID vem de", "Autent.", "Posse", "Observação"]
            trs = [[Paragraph(f"<b>{h}</b>", S_CELL) for h in hdr]]
            for r in D.ROTAS:
                trs.append([Paragraph(escape(r[0]), ParagraphStyle("rc", parent=S_CELL, fontName="DVM", fontSize=6.6, leading=8.6)),
                            Paragraph(escape(r[1]), S_MONO_CELL), Paragraph(escape(r[2]), S_CELL),
                            Paragraph(escape(r[3]), S_CELL), Paragraph(escape(r[4]), S_CELL), Paragraph(escape(r[5]), S_CELL)])
            rt = Table(trs, colWidths=[4.3 * cm, 2.5 * cm, 2.1 * cm, 1.8 * cm, 1.4 * cm, 4.9 * cm], repeatRows=1)
            rt.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), C_SOFT), ("GRID", (0, 0), (-1, -1), 0.4, C_LINE),
                                    ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 3),
                                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
            story.append(rt)
            story.append(Paragraph("As 2 rotas sombreadas do crud() (GET /api/alertas e PUT /api/climatizadores/:id) são "
                                   "substituídas pelas dedicadas registradas antes (server.js:123, :130). 35 (crud) + 14 "
                                   "dedicadas = 49 registradas.", S_CAP))

        fortes = [s for s in D.FORTES if s["cat"] == cat]
        if fortes:
            story.append(Paragraph("Verificado e correto", S_H3))
            for s in fortes:
                story.append(Paragraph(f"<font color='{D.COR_FORTE}'><b>✔ {s['id']} — {escape(s['titulo'])}.</b></font> "
                                       f"{inline(s['evidencia'])}", S_BULLET))

    # ---------------------------------------------------- COBERTURA ---
    story += [PageBreak()] + h1("Cobertura da auditoria (arquivo por arquivo)")
    rows = [[Paragraph(f"<b>{h}</b>", S_CELL) for h in ("Arquivo", "Método", "Resultado")]]
    for a, b, c in D.COBERTURA:
        rows.append([Paragraph(escape(a), ParagraphStyle("cv", parent=S_CELL, fontName="DVM", fontSize=6.8, leading=9)),
                     Paragraph(escape(b), S_CELL), Paragraph(escape(c), S_CELL)])
    ct = Table(rows, colWidths=[6.2 * cm, 3.6 * cm, 7.2 * cm], repeatRows=1)
    ct.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), C_SOFT), ("GRID", (0, 0), (-1, -1), 0.4, C_LINE),
                            ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5)]))
    story.append(ct)

    # ------------------------------------------------- RECOMENDAÇÕES ---
    story += [PageBreak()] + h1("Recomendações priorizadas")
    pc = {"P1": SEVC["Crítica"], "P2": SEVC["Alta"], "P3": SEVC["Baixa"]}
    story.append(P("P1 = corrigir antes de qualquer uso fora de ambiente isolado · P2 = próximo ciclo · P3 = melhoria "
                   "contínua. As correções P1 são interdependentes: autenticação sem CORS restrito ainda permite "
                   "ataques a partir do navegador do operador."))
    rows = [[Paragraph(f"<b>{h}</b>", S_CELL) for h in ("Prioridade", "Ação", "Referência")]]
    for p, txt, ref in D.RECOMENDACOES:
        pp = Paragraph(f'<font color="white"><b>{p}</b></font>', ParagraphStyle("pp", fontName="DV-B", fontSize=8, leading=10, alignment=TA_CENTER))
        rows.append([pp, Paragraph(inline(txt), S_CELL), Paragraph(escape(ref), S_CELL)])
    rt = Table(rows, colWidths=[2.3 * cm, 10.7 * cm, 4.0 * cm], repeatRows=1)
    style = [("BACKGROUND", (0, 0), (-1, 0), C_SOFT), ("GRID", (0, 0), (-1, -1), 0.4, C_LINE),
             ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 5),
             ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]
    for i, (p, _, _) in enumerate(D.RECOMENDACOES, 1):
        style.append(("BACKGROUND", (0, i), (0, i), pc[p]))
    rt.setStyle(TableStyle(style))
    story.append(rt)

    # ------------------------------------------------ ISSUES GITHUB ---
    story += [PageBreak()] + h1("ISSUES PARA O GITHUB")
    story.append(P(f"{len(D.ISSUES)} issues prontas para copiar e colar (achados triviais e relacionados foram "
                   "agrupados). Cada bloco vai de `--- ISSUE n ---` até `--- FIM ISSUE n ---`; cole o título no campo "
                   "de título e o restante no corpo. As linhas aqui estão quebradas para caber na página — a versão "
                   "sem quebras está em `docs/security-audit/issues-github.md`."))
    md_all = []
    for n, it in enumerate(D.ISSUES, 1):
        md = issue_md(n, it)
        md_all.append(md)
        story.append(CondPageBreak(8 * cm))
        story.append(Paragraph(f"Issue {n} · {escape(it['titulo'])}", S_H3))
        story.append(XPreformatted(escape(wrap_md(md)), S_ISSUE))

    with open(MD_PATH, "w", encoding="utf-8") as f:
        f.write("# Issues de segurança — " + D.PROJETO + "\n\n"
                f"Gerado em {D.DATA_AUDITORIA} a partir de dados_auditoria.py. "
                "Cada bloco entre `--- ISSUE n ---` e `--- FIM ISSUE n ---` é uma issue.\n\n")
        f.write("\n\n".join(md_all) + "\n")

    doc = SimpleDocTemplate(PDF_PATH, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm,
                            bottomMargin=2 * cm, title=TITULO, author="Auditoria de segurança",
                            subject="Relatório de auditoria de segurança")
    doc.build(story, canvasmaker=NumberedCanvas)
    print("PDF:", PDF_PATH)
    print("MD :", MD_PATH)


if __name__ == "__main__":
    build()
