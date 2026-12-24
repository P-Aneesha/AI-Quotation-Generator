"""Server-side HTML/PDF export for quotations (WeasyPrint with clear fallback)."""

from __future__ import annotations

import html
import logging
from typing import Any

from django.conf import settings
from django.http import HttpResponse, JsonResponse

logger = logging.getLogger("quotations.pdf")


def _esc(val: Any) -> str:
    return html.escape("" if val is None else str(val))


def _nl2br(val: Any) -> str:
    return _esc(val).replace("\n", "<br>")


def _money(amount: Any, currency: str) -> str:
    symbols = {"USD": "$", "EUR": "€", "INR": "₹", "GBP": "£"}
    sym = symbols.get(currency, f"{currency} ")
    try:
        num = float(amount or 0)
    except (ValueError, TypeError):
        num = 0.0
    return f"{sym}{num:,.2f}"


def _build_html(q: dict[str, Any], request=None) -> str:
    comp = q.get("company") or {}
    cli = q.get("client") or {}
    cur = q.get("currency") or "USD"
    totals = q.get("totals") or {}
    items = q.get("items") or []
    logo_url = q.get("logoDataUrl") or ""
    sig_url = q.get("signatureDataUrl") or ""
    if request:
        if logo_url.startswith("/"):
            logo_url = request.build_absolute_uri(logo_url)
        if sig_url.startswith("/"):
            sig_url = request.build_absolute_uri(sig_url)

    accent_map = {
        "classic": "#111827",
        "modern": "#4f46e5",
        "minimal": "#475569",
        "bold": "#0f172a",
        "corporate": "#334155",
        "creative": "#7c3aed",
    }
    accent = accent_map.get(q.get("templateId") or "modern", "#4f46e5")

    rows = []
    for idx, it in enumerate(items, 1):
        rows.append(
            f"""
            <tr>
              <td>{idx}. {_esc(it.get("description"))}</td>
              <td class="num center">{_esc(it.get("quantity"))}</td>
              <td class="num">{_money(it.get("unitPrice"), cur)}</td>
              <td class="num">{float(it.get("discountPct") or 0):g}%</td>
              <td class="num">{float(it.get("taxPct") or 0):g}%</td>
              <td class="num bold">{_money(it.get("total"), cur)}</td>
            </tr>
            """
        )

    logo_html = f'<img src="{_esc(logo_url)}" style="max-height:48px;max-width:160px;margin-bottom:8px;">' if logo_url else ""
    sig_html = (
        f'<img src="{_esc(sig_url)}" style="max-height:54px;max-width:180px;display:block;margin-bottom:4px;">'
        if sig_url
        else '<div style="height:44px;border-bottom:1px dashed #94a3b8;width:180px;"></div>'
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<style>
  @page {{ size: A4; margin: 16mm; }}
  body {{ font-family: Arial, Helvetica, sans-serif; color: #0f172a; font-size: 11px; line-height: 1.45; }}
  .header {{ display: flex; justify-content: space-between; border-bottom: 3px solid {accent}; padding-bottom: 14px; margin-bottom: 16px; }}
  .title {{ font-size: 24px; font-weight: 800; color: {accent}; letter-spacing: 0.04em; margin: 0; }}
  .meta {{ display: table; width: 100%; border: 1px solid #e2e8f0; background: #f8fafc; margin-bottom: 16px; }}
  .meta-cell {{ display: table-cell; padding: 8px 10px; width: 25%; vertical-align: top; }}
  .label {{ font-size: 9px; text-transform: uppercase; color: #64748b; font-weight: 700; margin-bottom: 2px; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 12px; }}
  th {{ background: {accent}; color: #fff; text-align: left; padding: 8px; font-size: 10px; }}
  td {{ border-bottom: 1px solid #e2e8f0; padding: 8px; vertical-align: top; }}
  .num {{ text-align: right; white-space: nowrap; }}
  .center {{ text-align: center; }}
  .bold {{ font-weight: 700; }}
  .totals {{ width: 260px; margin-left: auto; margin-top: 14px; }}
  .totals td {{ border: none; padding: 4px 6px; }}
  .grand td {{ border-top: 2px solid {accent}; font-size: 13px; font-weight: 800; color: {accent}; padding-top: 8px; }}
  .notes {{ margin-top: 18px; border-top: 1px solid #e2e8f0; padding-top: 10px; }}
  .sig {{ margin-top: 28px; }}
</style>
</head>
<body>
  <div class="header">
    <div>
      {logo_html}
      <div style="font-size:15px;font-weight:700;">{_esc(comp.get("name"))}</div>
      <div>{_nl2br(comp.get("address"))}</div>
      <div>{_esc(comp.get("email"))}{(" • " + _esc(comp.get("phone"))) if comp.get("phone") else ""}</div>
      {f'<div>Tax/GST ID: {_esc(comp.get("taxId"))}</div>' if comp.get("taxId") else ""}
    </div>
    <div style="text-align:right;">
      <h1 class="title">QUOTATION</h1>
      <div style="margin-top:4px;font-weight:700;">{_esc(q.get("number"))}</div>
      <div style="color:#64748b;">Status: {_esc(q.get("status"))}</div>
    </div>
  </div>

  <div class="meta">
    <div class="meta-cell"><div class="label">Quotation #</div><strong>{_esc(q.get("number"))}</strong></div>
    <div class="meta-cell"><div class="label">Issue Date</div><strong>{_esc(q.get("issueDate") or "—")}</strong></div>
    <div class="meta-cell"><div class="label">Valid Until</div><strong>{_esc(q.get("validUntil") or "—")}</strong></div>
    <div class="meta-cell"><div class="label">Reference</div><strong>{_esc(q.get("reference") or "—")}</strong></div>
  </div>

  <div style="margin-bottom:14px;">
    <div class="label">Prepared For</div>
    <div style="font-size:13px;font-weight:700;">{_esc(cli.get("name"))}</div>
    {f'<div>Attn: {_esc(cli.get("contactPerson"))}</div>' if cli.get("contactPerson") else ""}
    <div>{_nl2br(cli.get("address"))}</div>
    <div>{_esc(cli.get("email"))}{(" • " + _esc(cli.get("phone"))) if cli.get("phone") else ""}</div>
  </div>

  <table>
    <thead>
      <tr>
        <th>Description</th>
        <th class="center">Qty</th>
        <th class="num">Unit Price</th>
        <th class="num">Disc %</th>
        <th class="num">Tax %</th>
        <th class="num">Line Total</th>
      </tr>
    </thead>
    <tbody>
      {"".join(rows)}
    </tbody>
  </table>

  <table class="totals">
    <tr><td>Subtotal</td><td class="num">{_money(totals.get("subtotal"), cur)}</td></tr>
    <tr><td>Discount Total</td><td class="num">-{_money(totals.get("discountTotal"), cur)}</td></tr>
    <tr><td>Taxable Amount</td><td class="num">{_money(totals.get("taxableTotal"), cur)}</td></tr>
    <tr><td>GST / Tax Total</td><td class="num">{_money(totals.get("taxTotal"), cur)}</td></tr>
    <tr class="grand"><td>Grand Total</td><td class="num">{_money(totals.get("grandTotal"), cur)}</td></tr>
  </table>

  <div class="notes">
    {f'<div><strong>Payment Terms:</strong> {_nl2br(q.get("paymentTerms"))}</div>' if q.get("paymentTerms") else ""}
    {f'<div style="margin-top:6px;"><strong>Delivery Timeline:</strong> {_nl2br(q.get("deliveryTimeline"))}</div>' if q.get("deliveryTimeline") else ""}
    {f'<div style="margin-top:6px;"><strong>Notes:</strong> {_nl2br(q.get("notes"))}</div>' if q.get("notes") else ""}
    {f'<div style="margin-top:6px;"><strong>Terms &amp; Conditions:</strong><br>{_nl2br(q.get("terms"))}</div>' if q.get("terms") else ""}
  </div>

  <div class="sig">
    {sig_html}
    <div style="font-weight:700;margin-top:4px;">Authorised Signatory</div>
    <div style="color:#64748b;">{_esc(comp.get("name"))}</div>
  </div>
</body>
</html>"""


def export_quotation_pdf_response(quotation_dict: dict[str, Any], request=None):
    html_str = _build_html(quotation_dict, request=request)
    try:
        from weasyprint import HTML  # type: ignore

        pdf_bytes = HTML(string=html_str, base_url=str(settings.BASE_DIR)).write_pdf()
    except Exception as exc:
        logger.warning("WeasyPrint PDF generation unavailable (%s); client print fallback can be used.", type(exc).__name__)
        return JsonResponse(
            {
                "detail": "Server-side PDF engine (WeasyPrint/GTK) is unavailable on this host. Use the browser Print / Save as PDF fallback.",
                "fallback": "print",
            },
            status=501,
        )

    filename = "".join(c for c in str(quotation_dict.get("number") or "quotation") if c.isalnum() or c in ("-", "_"))
    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{filename or "quotation"}.pdf"'
    return response
