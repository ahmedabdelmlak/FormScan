"""Save read invoices as Excel, Word or PDF. Values to check (flags) are filled in yellow, with the reason.

Each invoice is a dict: file, page, header{}, lines[{}], totals{}, flags{cell id: reason}
(cell ids: header.<key>, lines.<i>.<key>, totals.<key>), as made by invoice.read_invoice.
"""
import html
from pathlib import Path

from invoice import num

YELLOW = "FFF2B3"


def _hdr_cols(model):
    return [(f"header.{f['key']}", f["name"]) for f in model["header"]]


def _tot_cols(model):
    return [(f"totals.{t['key']}", t["name"]) for t in model["totals"]]


def _get(inv, cid):
    part, *rest = cid.split(".")
    if part == "tables":  # tables.<key>.<row>.<column>: the other tables of the page
        rows = inv.get("tables", {}).get(rest[0], [])
        return rows[int(rest[1])].get(rest[2], "") if int(rest[1]) < len(rows) else ""
    if part == "lines":
        return inv["lines"][int(rest[0])].get(rest[1], "")
    return inv[part].get(rest[0], "")


def _status(inv):
    return "À vérifier" if inv["flags"] else "OK"


def _tables(model):
    return [t for t in model.get("tables", []) if not t.get("hidden")]


def _numeric(model, cid):
    """'num', 'int' or '' (text)."""
    if cid.startswith("tables."):
        _, key, _, col = cid.split(".", 3)
        t = next((t for t in _tables(model) if t["key"] == key), None)
        return next((c["type"] for c in (t or {}).get("columns", []) if c["key"] == col and c["type"] != "text"), "")
    if cid.startswith("totals."):
        return "num"
    if cid.startswith("lines."):
        key = cid.split(".")[2]
        return next((c["type"] for c in model["columns"] if c["key"] == key and c["type"] != "text"), "")
    return ""


# ------------------------------------------------------------------ Excel
def to_excel(invs, model, path):
    from openpyxl import Workbook
    from openpyxl.comments import Comment
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    head_fill, head_font = PatternFill("solid", fgColor="1B5FD1"), Font(bold=True, color="FFFFFF")
    yellow = PatternFill("solid", fgColor=YELLOW)

    def sheet(ws, header, rows):
        ws.append(header)
        for c in ws[1]:
            c.fill, c.font, c.alignment = head_fill, head_font, Alignment(vertical="center", wrap_text=True)
        for values in rows:
            ws.append([v for v, _, _ in values])
            r = ws.max_row
            for j, (v, flag, isnum) in enumerate(values, 1):
                cell = ws.cell(r, j)
                if isnum and isinstance(v, float):
                    cell.number_format = "0" if isnum == "int" else "#,##0.000"
                if flag:
                    cell.fill = yellow
                    cell.comment = Comment(flag, "FormScan")
        for j in range(1, len(header) + 1):
            width = max(len(str(ws.cell(i, j).value or "")) for i in range(1, ws.max_row + 1))
            ws.column_dimensions[get_column_letter(j)].width = min(48, max(10, width + 2))
        ws.freeze_panes = "A2"
        ws.row_dimensions[1].height = 30

    def val(inv, cid):
        v = _get(inv, cid)
        kind = _numeric(model, cid)
        if kind:
            n = num(v)
            return (n if n is not None else v), inv["flags"].get(cid), kind
        return v, inv["flags"].get(cid), False

    ws = wb.active
    ws.title = "Formulaires" if model.get("kind") == "form" else "Factures"
    hc, tc = _hdr_cols(model), _tot_cols(model)
    has_lines = bool(model["columns"])  # a form (fiche, demande) has no article table
    sheet(ws, ["Fichier", "Page"] + [n for _, n in hc] + [n for _, n in tc] + (["Lignes"] if has_lines else []) + ["Statut"],
          [[(Path(i["file"]).name, None, False), (i.get("page", 1), None, False)] + [val(i, c) for c, _ in hc + tc]
           + ([(len(i["lines"]), None, False)] if has_lines else [])
           + [(_status(i), "Valeurs en jaune à vérifier" if i["flags"] else None, False)]
           for i in invs])
    if has_lines:
        _lines_sheet(wb, invs, model, sheet, val)
    used = {ws.title, "Lignes"}
    for t in _tables(model):  # one sheet per other table of the page
        name = "".join(ch for ch in t["title"] if ch not in '[]:*?/\\')[:31].strip() or "Tableau"
        while name in used:
            name = name[:28] + "_" + str(len(used))
        used.add(name)
        cols = [c for c in t["columns"] if not c.get("hidden")]
        rows = []
        for i in invs:
            ident = i["header"].get("numero") or Path(i["file"]).name
            for k, _ in enumerate(i.get("tables", {}).get(t["key"], [])):
                rows.append([(ident, None, False)] + [val(i, f"tables.{t['key']}.{k}.{c['key']}") for c in cols])
        sheet(wb.create_sheet(name), ["Document"] + [c["name"] for c in cols], rows)
    wb.save(path)


def to_excel_sheets(invs, model, path):
    """One workbook: the summary sheets of to_excel, then one sheet per document (its informations, its articles,
    its totals), named after its number. Values to check stay yellow with the reason as a comment (owner 2026-11-19)."""
    from openpyxl import load_workbook
    from openpyxl.comments import Comment
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    to_excel(invs, model, path)
    wb = load_workbook(path)
    head_fill, head_font, bold = PatternFill("solid", fgColor="1B5FD1"), Font(bold=True, color="FFFFFF"), Font(bold=True)
    yellow = PatternFill("solid", fgColor=YELLOW)
    used = {ws.title.lower() for ws in wb.worksheets}

    def put(ws, r, c, v, flag=None, cid=None, head=False):
        if cid and _numeric(model, cid):
            n = num(v)
            v = n if n is not None else v
        cell = ws.cell(r, c, v)
        if isinstance(v, float):
            cell.number_format = "#,##0.000"
        if head:
            cell.fill, cell.font = head_fill, head_font
        if flag:
            cell.fill = yellow
            cell.comment = Comment(flag, "FormScan")
        return cell

    for k, inv in enumerate(invs, 1):
        base = str(inv["header"].get("numero") or f"{Path(inv['file']).stem} p{inv.get('page', 1)}")
        name = "".join("-" if ch in '[]:*?/\\' else ch for ch in base).strip()[:28] or f"Document {k}"
        while name.lower() in used:
            name = f"{name[:24]} ({k})"
        used.add(name.lower())
        ws = wb.create_sheet(name)
        fl = inv["flags"]
        r = 1
        put(ws, r, 1, "Fichier", head=True)
        put(ws, r, 2, f"{Path(inv['file']).name}  ·  page {inv.get('page', 1)}", head=True)
        r += 1
        for cid, n in _hdr_cols(model):
            ws.cell(r, 1, n).font = bold
            put(ws, r, 2, _get(inv, cid), fl.get(cid), cid)
            r += 1
        cols = [(c["key"], c["name"]) for c in model.get("columns") or [] if not c.get("hidden")]
        if cols:
            r += 1
            for j, (_, n) in enumerate(cols, 1):
                put(ws, r, j, n, head=True)
            r += 1
            for li, _ in enumerate(inv["lines"]):
                for j, (key, _) in enumerate(cols, 1):
                    cid = f"lines.{li}.{key}"
                    put(ws, r, j, _get(inv, cid), fl.get(cid), cid)
                r += 1
        tc = _tot_cols(model)
        if tc:
            r += 1
            for cid, n in tc:
                ws.cell(r, 1, n).font = bold
                put(ws, r, 2, _get(inv, cid), fl.get(cid), cid)
                r += 1
        ws.column_dimensions["A"].width = 26
        ws.column_dimensions["B"].width = 40
        for j in range(3, len(cols) + 1):
            ws.column_dimensions[get_column_letter(j)].width = 16
    wb.save(path)


def _lines_sheet(wb, invs, model, sheet, val):
    ws2 = wb.create_sheet("Lignes")
    cols = [(c["key"], c["name"]) for c in model["columns"]]
    rows = []
    for i in invs:
        for k, _ in enumerate(i["lines"]):
            rows.append([(i["header"].get("numero", ""), None, False), (i["header"].get("date", ""), None, False)]
                        + [val(i, f"lines.{k}.{key}") for key, _ in cols])
    sheet(ws2, ["Facture N°", "Date"] + [n for _, n in cols], rows)


# ------------------------------------------------------------------ shared report (Word and PDF)
def _sections(invs, model):
    """[(title, [(table title, header row, [[(text, flag)]])])] for one report per invoice."""
    out = []
    for i in invs:
        hc, tc = _hdr_cols(model), _tot_cols(model)
        info = [[(n, None), (_get(i, c), i["flags"].get(c))] for c, n in hc]
        lines = [[(ln.get(c["key"], ""), i["flags"].get(f"lines.{k}.{c['key']}")) for c in model["columns"]]
                 for k, ln in enumerate(i["lines"])]
        tots = [[(n, None), (_get(i, c), i["flags"].get(c))] for c, n in tc]
        if model.get("kind") == "form":
            title = f"{Path(i['file']).stem}" + (f" — {info[0][1][0]}" if info and info[0][1][0] else "")
        else:
            title = f"Facture N° {i['header'].get('numero') or '?'} — {i['header'].get('date', '')}"
        pg = str(i.get("page", 1))
        sub = (f"{Path(i['file']).name}" + ("" if pg == "1" else f", page{'s' if not pg.isdigit() else ''} {pg}")
               + f" — {_status(i)}")
        tables = [("Informations", None, info)]
        if model["columns"]:
            tables.append(("Articles", [c["name"] for c in model["columns"]], lines))
        if tc:
            tables.append(("Totaux", None, tots))
        for t in _tables(model):  # the other tables of the page
            cols = [c for c in t["columns"] if not c.get("hidden")]
            rows = [[(ln.get(c["key"], ""), i["flags"].get(f"tables.{t['key']}.{k}.{c['key']}")) for c in cols]
                    for k, ln in enumerate(i.get("tables", {}).get(t["key"], []))]
            if rows:
                tables.append((t["title"], [c["name"] for c in cols], rows))
        out.append((title, sub, tables))
    return out


def to_word(invs, model, path):
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt, RGBColor

    def shade(cell, color):
        tcPr = cell._tc.get_or_add_tcPr()
        s = OxmlElement("w:shd")
        s.set(qn("w:val"), "clear")
        s.set(qn("w:color"), "auto")
        s.set(qn("w:fill"), color)
        tcPr.append(s)

    doc = Document()
    sec = doc.sections[0]
    if len(model["columns"]) > 5:
        sec.orientation = WD_ORIENT.LANDSCAPE
        sec.page_width, sec.page_height = sec.page_height, sec.page_width
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(10.5)
    doc.add_heading(f"{model['title']} — {len(invs)} facture(s)", 0)
    p = doc.add_paragraph("Lu par FormScan sur ce PC. Les cases en jaune sont à vérifier sur la facture papier.")
    p.runs[0].italic = True
    for n, (title, sub, tables) in enumerate(_sections(invs, model)):
        if n:
            doc.add_page_break()
        doc.add_heading(title, 1)
        doc.add_paragraph(sub).runs[0].font.color.rgb = RGBColor(0x55, 0x65, 0x75)
        for ttitle, head, rows in tables:
            doc.add_heading(ttitle, 2)
            t = doc.add_table(rows=0, cols=len(head) if head else 2)
            t.style = "Table Grid"
            if head:
                cells = t.add_row().cells
                for c, h in zip(cells, head):
                    c.text = h
                    c.paragraphs[0].runs[0].bold = True
                    c.paragraphs[0].runs[0].font.color.rgb = RGBColor(255, 255, 255)
                    shade(c, "1B5FD1")
            for row in rows:
                cells = t.add_row().cells
                for j, (c, (text, flag)) in enumerate(zip(cells, row)):
                    c.text = str(text)
                    if not head and j == 0:
                        c.paragraphs[0].runs[0].bold = True
                    if flag:
                        shade(c, YELLOW)
                        r = c.add_paragraph().add_run(flag)
                        r.font.size = Pt(8)
                        r.font.color.rgb = RGBColor(0x8A, 0x5A, 0x00)
    doc.save(path)


def report_html(invs, model) -> str:
    e = html.escape
    css = ("body{font-family:'Segoe UI',Arial;font-size:10pt;color:#1f2937} h1{color:#0b3d5c;font-size:18pt}"
           "h2{color:#1b5fd1;font-size:14pt;margin-top:4pt} h3{font-size:11pt;color:#0b3d5c;margin:8pt 0 3pt}"
           ".sub{color:#5b6b7c} table{border-collapse:collapse;width:100%} td,th{border:1px solid #9aa9b8;padding:3pt 5pt}"
           "th{background:#1b5fd1;color:#fff} td.k{font-weight:bold;background:#eef3fa;width:30%}"
           f"td.y{{background:#{YELLOW}}} .why{{color:#8a5a00;font-size:8pt}}")
    parts = [f"<html><head><meta charset='utf-8'><style>{css}</style></head><body>",
             f"<h1>{e(model['title'])} — {len(invs)} facture(s)</h1>",
             "<p class='sub'><i>Lu par FormScan sur ce PC. Les cases en jaune sont à vérifier sur la facture papier.</i></p>"]
    for n, (title, sub, tables) in enumerate(_sections(invs, model)):
        if n:
            parts.append("<div style='page-break-before:always'></div>")
        parts.append(f"<h2>{e(title)}</h2><p class='sub'>{e(sub)}</p>")
        for ttitle, head, rows in tables:
            width = "100%" if head else "62%"
            parts.append(f"<h3>{e(ttitle)}</h3><table width='{width}' cellspacing='0' cellpadding='5'>")
            if head:
                parts.append("<tr>" + "".join(f"<th>{e(h)}</th>" for h in head) + "</tr>")
            for row in rows:
                tds = []
                for j, (text, flag) in enumerate(row):
                    cls = "k" if (not head and j == 0) else ("y" if flag else "")
                    why = f"<br><span class='why'>{e(flag)}</span>" if flag else ""
                    tds.append(f"<td class='{cls}'>{e(str(text))}{why}</td>")
                parts.append("<tr>" + "".join(tds) + "</tr>")
            parts.append("</table>")
    parts.append("</body></html>")
    return "".join(parts)


def to_pdf(invs, model, path):
    from PySide6.QtCore import QMarginsF
    from PySide6.QtGui import QGuiApplication, QPageLayout, QPageSize, QPdfWriter, QTextDocument

    app = QGuiApplication.instance() or QGuiApplication([])  # noqa: F841
    w = QPdfWriter(str(path))
    landscape = len(model["columns"]) > 5
    w.setPageLayout(QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Landscape if landscape else QPageLayout.Portrait,
                                QMarginsF(12, 12, 12, 12), QPageLayout.Millimeter))
    w.setResolution(110)
    doc = QTextDocument()
    doc.setHtml(report_html(invs, model))
    doc.setPageSize(w.pageLayout().paintRectPixels(w.resolution()).size().toSizeF())
    doc.print_(w)


SAVERS = {"excel": (to_excel, ".xlsx", "Excel (*.xlsx)"), "word": (to_word, ".docx", "Word (*.docx)"),
          "pdf": (to_pdf, ".pdf", "PDF (*.pdf)")}


def save_each(invs, model, fmt, folder) -> list[str]:
    """One file per document (same format), named after the scanned file: facture12.pdf -> facture12.xlsx."""
    import re as _re
    fn, ext, _ = SAVERS[fmt]
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    out, used = [], set()
    for inv in invs:
        stem = _re.sub(r'[<>:"/\|?*]+', "_", Path(inv["file"]).stem).strip() or "document"
        if inv.get("page", 1) and int(inv.get("page", 1)) > 1:
            stem += f"_page{inv['page']}"
        name, k = stem, 2
        while name.lower() in used or (folder / f"{name}{ext}").exists():
            name, k = f"{stem}_{k}", k + 1
        used.add(name.lower())
        p = folder / f"{name}{ext}"
        fn([inv], model, str(p))
        out.append(str(p))
    return out
