from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from xml.sax.saxutils import escape

from app.calculations.financial import money
from app.reports.formatting import format_value
from app.services.constants import SHIPPING_CUSTOMER_DIRECT, SHIPPING_PAYER_LABELS


def _payment_label(method: str) -> str:
    clean = (method or "Efectivo").strip()
    lower = clean.casefold()
    if lower == "efectivo":
        return "Efectivo"
    if any(token in lower for token in ("nequi", "daviplata", "transferencia", "app", "qr")):
        return f"App / Transferencia ({clean})"
    return clean


def _delivery_summary(sale) -> tuple[bool, str, str]:
    address = (sale.customer_address or "").strip()
    shipping_charge = money(sale.shipping_charge)
    shipping_cost = money(sale.shipping_cost)
    has_delivery = bool(
        address
        or shipping_charge > 0
        or shipping_cost > 0
        or sale.shipping_payer == SHIPPING_CUSTOMER_DIRECT
    )
    if not has_delivery:
        return False, "No aplica (entrega en tienda)", "—"
    payer_label = SHIPPING_PAYER_LABELS.get(sale.shipping_payer, sale.shipping_payer)
    return True, f"Sí · {payer_label}", address or "No especificada"


def export_sale_receipt_pdf(
    sale,
    path: str | Path,
    *,
    business_name: str = "Tecnocity",
    cash_received: Decimal | int | str | None = None,
    change_due: Decimal | int | str | None = None,
    paper: str = "a4",
) -> Path:
    """Generate a customer-facing payment receipt PDF (A4 or 80mm thermal)."""
    try:
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_LEFT, TA_RIGHT
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    except ModuleNotFoundError as exc:
        raise RuntimeError("La generación de comprobantes PDF requiere reportlab. Ejecuta pip install -r requirements.txt") from exc

    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)

    thermal = (paper or "a4").lower() == "80mm"
    page_size = (80 * mm, 240 * mm) if thermal else A4
    margin = 5 * mm if thermal else 14 * mm
    usable_width = page_size[0] - (2 * margin)

    document = SimpleDocTemplate(
        str(destination),
        pagesize=page_size,
        leftMargin=margin,
        rightMargin=margin,
        topMargin=margin,
        bottomMargin=margin,
        title=f"Comprobante {sale.number}",
        author=business_name or "Tecnocity",
    )

    styles = getSampleStyleSheet()
    brand_style = ParagraphStyle(
        "ReceiptBrand",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=13 if thermal else 18,
        leading=15 if thermal else 22,
        textColor=colors.HexColor("#111827"),
        alignment=TA_LEFT,
        spaceAfter=2,
    )
    sub_style = ParagraphStyle(
        "ReceiptSub",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=9 if thermal else 11,
        leading=11 if thermal else 14,
        textColor=colors.HexColor("#2563EB"),
        spaceAfter=4,
    )
    meta_style = ParagraphStyle(
        "ReceiptMeta",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=7.5 if thermal else 9,
        leading=9.5 if thermal else 12,
        textColor=colors.HexColor("#334155"),
        spaceAfter=2,
    )
    section_style = ParagraphStyle(
        "ReceiptSection",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8 if thermal else 10,
        leading=10 if thermal else 13,
        textColor=colors.HexColor("#111827"),
        spaceBefore=4,
        spaceAfter=3,
    )
    cell_style = ParagraphStyle(
        "ReceiptCell",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=7 if thermal else 8.8,
        leading=8.8 if thermal else 11,
        textColor=colors.HexColor("#172033"),
    )
    head_style = ParagraphStyle(
        "ReceiptHead",
        parent=cell_style,
        fontName="Helvetica-Bold",
        textColor=colors.white,
    )
    right_cell_style = ParagraphStyle(
        "ReceiptRightCell",
        parent=cell_style,
        alignment=TA_RIGHT,
    )
    total_style = ParagraphStyle(
        "ReceiptTotal",
        parent=right_cell_style,
        fontName="Helvetica-Bold",
        fontSize=8.5 if thermal else 10.5,
        textColor=colors.HexColor("#111827"),
    )

    clean_business = (business_name or "Tecnocity").strip() or "Tecnocity"
    sale_dt = sale.sale_date.strftime("%d/%m/%Y %H:%M:%S")
    has_delivery, delivery_mode, delivery_address = _delivery_summary(sale)
    payment_label = _payment_label(sale.payment_method)

    story = [
        Paragraph(escape(clean_business.upper()), brand_style),
        Paragraph("COMPROBANTE DE PAGO", sub_style),
        Paragraph(
            f"<b>Venta N.°:</b> {escape(sale.number)} &nbsp;&nbsp;|&nbsp;&nbsp; "
            f"<b>Fecha y hora:</b> {escape(sale_dt)} &nbsp;&nbsp;|&nbsp;&nbsp; "
            f"<b>Estado:</b> {escape(sale.status)}",
            meta_style,
        ),
        Spacer(1, 3 * mm),
        Paragraph("Datos del cliente y entrega", section_style),
    ]

    info_rows = [
        [Paragraph("<b>Cliente</b>", cell_style), Paragraph(escape(sale.customer_name or "Cliente general"), cell_style)],
        [Paragraph("<b>Teléfono</b>", cell_style), Paragraph(escape(sale.customer_phone or "No registrado"), cell_style)],
        [Paragraph("<b>Correo</b>", cell_style), Paragraph(escape(sale.customer_email or "No registrado"), cell_style)],
        [Paragraph("<b>Domicilio</b>", cell_style), Paragraph(escape(delivery_mode), cell_style)],
    ]
    if has_delivery:
        info_rows.append([Paragraph("<b>A dónde / Dirección</b>", cell_style), Paragraph(escape(delivery_address), cell_style)])
        info_rows.append([Paragraph("<b>Estado de entrega</b>", cell_style), Paragraph(escape(sale.delivery_status or "PENDIENTE"), cell_style)])

    label_col = usable_width * (0.34 if thermal else 0.26)
    info_table = Table(info_rows, colWidths=[label_col, usable_width - label_col], hAlign="LEFT")
    info_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#E2E8F0")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
    ]))
    story.extend([info_table, Spacer(1, 4 * mm), Paragraph("Detalle de la compra", section_style)])

    if thermal:
        col_widths = [usable_width * 0.44, usable_width * 0.14, usable_width * 0.20, usable_width * 0.22]
        items_data = [[
            Paragraph("Producto", head_style),
            Paragraph("Cant.", head_style),
            Paragraph("Unit.", head_style),
            Paragraph("Total", head_style),
        ]]
        for item in sale.items:
            items_data.append([
                Paragraph(escape(f"{item.product_name_snapshot} ({item.sku_snapshot})"), cell_style),
                Paragraph(str(item.quantity), right_cell_style),
                Paragraph(escape(format_value(item.unit_sale_price, "money")), right_cell_style),
                Paragraph(escape(format_value(item.line_total, "money")), right_cell_style),
            ])
    else:
        col_widths = [usable_width * 0.16, usable_width * 0.40, usable_width * 0.10, usable_width * 0.17, usable_width * 0.17]
        items_data = [[
            Paragraph("SKU", head_style),
            Paragraph("Producto", head_style),
            Paragraph("Cant.", head_style),
            Paragraph("Precio unit.", head_style),
            Paragraph("Total", head_style),
        ]]
        for item in sale.items:
            items_data.append([
                Paragraph(escape(item.sku_snapshot or "—"), cell_style),
                Paragraph(escape(item.product_name_snapshot or "Producto"), cell_style),
                Paragraph(str(item.quantity), right_cell_style),
                Paragraph(escape(format_value(item.unit_sale_price, "money")), right_cell_style),
                Paragraph(escape(format_value(item.line_total, "money")), right_cell_style),
            ])

    items_table = Table(items_data, colWidths=col_widths, repeatRows=1, hAlign="LEFT")
    items_style = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#111827")),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#DCE2EA")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    for row_index in range(1, len(items_data)):
        if row_index % 2 == 0:
            items_style.append(("BACKGROUND", (0, row_index), (-1, row_index), colors.HexColor("#F8FAFC")))
    items_table.setStyle(TableStyle(items_style))
    story.extend([items_table, Spacer(1, 4 * mm), Paragraph("Resumen de pago", section_style)])

    summary_rows = [
        [Paragraph("Subtotal productos", cell_style), Paragraph(escape(format_value(sale.subtotal, "money")), right_cell_style)],
    ]
    if money(sale.discount) > 0:
        summary_rows.append([
            Paragraph("Descuento", cell_style),
            Paragraph(f"- {escape(format_value(sale.discount, 'money'))}", right_cell_style),
        ])
    if money(sale.shipping_charge) > 0:
        summary_rows.append([
            Paragraph("Domicilio cobrado", cell_style),
            Paragraph(escape(format_value(sale.shipping_charge, "money")), right_cell_style),
        ])
    total_label_style = ParagraphStyle(
        "ReceiptTotalLabel",
        parent=cell_style,
        fontName="Helvetica-Bold",
        fontSize=total_style.fontSize,
    )
    summary_rows.append([
        Paragraph("<b>TOTAL PAGADO</b>", total_label_style),
        Paragraph(escape(format_value(sale.total, "money")), total_style),
    ])
    summary_rows.append([
        Paragraph("Método de pago", cell_style),
        Paragraph(escape(payment_label), right_cell_style),
    ])

    if cash_received is not None:
        received = money(cash_received)
        if received > 0:
            change = money(change_due) if change_due is not None else max(Decimal("0.00"), money(received - money(sale.total)))
            summary_rows.append([Paragraph("Paga con (efectivo)", cell_style), Paragraph(escape(format_value(received, "money")), right_cell_style)])
            summary_rows.append([Paragraph("Cambio / Devuelta", cell_style), Paragraph(escape(format_value(change, "money")), right_cell_style)])

    summary_col = usable_width * 0.58
    summary_table = Table(summary_rows, colWidths=[summary_col, usable_width - summary_col], hAlign="LEFT")
    summary_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#E2E8F0")),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(summary_table)

    if (sale.notes or "").strip():
        story.extend([Spacer(1, 3 * mm), Paragraph(f"<b>Observaciones:</b> {escape(sale.notes.strip())}", meta_style)])

    story.extend([
        Spacer(1, 5 * mm),
        Paragraph(f"Gracias por tu compra en {escape(clean_business)}.", meta_style),
    ])

    document.build(story)
    if destination.stat().st_size < 100:
        raise RuntimeError("El comprobante PDF generado parece inválido o vacío.")
    return destination
