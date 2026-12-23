import json
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from datetime import date
from django.http import JsonResponse, HttpResponse
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_protect
from django.db import transaction
from django.core.exceptions import ValidationError
from .models import Quotation

CENT = Decimal("0.01")
def money(value):
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)

def parse_body(request):
    try:
        data = json.loads(request.body.decode("utf-8") or "{}")
        if not isinstance(data, dict):
            raise ValueError
        return data
    except (ValueError, UnicodeDecodeError):
        raise ValueError("Request body must be a valid JSON object.")

def parse_optional_date(value):
    if value is None or str(value).strip() == "":
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value).strip())
    except ValueError:
        raise ValueError("Date must be in YYYY-MM-DD format.")

def date_iso(value):
    if isinstance(value, date):
        return value.isoformat()
    return str(value) if value else ""

def validate_and_calculate(data):
    errors = {}
    number = str(data.get("number") or data.get("id") or "").strip()
    client = data.get("client") or {}
    company = data.get("company") or {}
    items = data.get("items")
    try:
        issue_date = parse_optional_date(data.get("issueDate"))
    except ValueError as exc:
        errors["issueDate"] = str(exc)
        issue_date = None
    try:
        valid_until = parse_optional_date(data.get("validUntil"))
    except ValueError as exc:
        errors["validUntil"] = str(exc)
        valid_until = None
    if not number:
        errors["number"] = "Quotation number is required."
    if not isinstance(client, dict) or not str(client.get("name", "")).strip():
        errors["client.name"] = "Customer name is required."
    if not isinstance(company, dict) or not str(company.get("name", "")).strip():
        errors["company.name"] = "Company name is required."
    if not isinstance(items, list) or not items:
        errors["items"] = "At least one line item is required."
        items = []

    normalized, subtotal, discount_total, taxable_total, tax_total = [], Decimal("0"), Decimal("0"), Decimal("0"), Decimal("0")
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            errors[f"items[{idx}]"] = "Each line item must be an object."
            continue
        desc = str(item.get("description", "")).strip()
        try:
            qty = Decimal(str(item.get("quantity", "")))
            price = Decimal(str(item.get("unitPrice", item.get("unit_price", ""))))
            disc = Decimal(str(item.get("discountPct", item.get("discount_pct", 0))))
            tax = Decimal(str(item.get("taxPct", item.get("tax_pct", 0))))
            if not qty.is_finite() or qty <= 0: raise ValueError("Quantity must be greater than zero.")
            if not price.is_finite() or price < 0: raise ValueError("Unit price cannot be negative.")
            if not disc.is_finite() or disc < 0 or disc > 100: raise ValueError("Discount must be between 0 and 100.")
            if not tax.is_finite() or tax < 0 or tax > 100: raise ValueError("Tax must be between 0 and 100.")
            if not desc: raise ValueError("Item description is required.")
        except (InvalidOperation, ValueError) as exc:
            errors[f"items[{idx}]"] = str(exc) or "Invalid numeric value."
            continue
        gross = money(qty * price)
        discount = money(gross * disc / Decimal("100"))
        before_tax = money(gross - discount)
        tax_amount = money(before_tax * tax / Decimal("100"))
        line_total = money(before_tax + tax_amount)
        normalized.append({
            **item, "description": desc, "quantity": float(qty),
            "unitPrice": float(price), "discountPct": float(disc), "taxPct": float(tax),
            "gross": float(gross), "discountAmount": float(discount),
            "beforeTax": float(before_tax), "taxAmount": float(tax_amount), "total": float(line_total)
        })
        subtotal += gross; discount_total += discount; taxable_total += before_tax; tax_total += tax_amount

    if errors:
        return None, errors
    status = str(data.get("status", "DRAFT")).upper()
    if status not in dict(Quotation.STATUS_CHOICES):
        return None, {"status": "Invalid quotation status."}
    currency = str(data.get("currency") or "USD").upper()
    if len(currency) != 3 or not currency.isalpha():
        return None, {"currency": "Currency must be a 3-letter currency code."}
    result = {
        "number": number, "status": status,
        "issue_date": issue_date,
        "valid_until": valid_until,
        "currency": currency, "reference": str(data.get("reference", "")),
        "company": company, "client": client, "items": normalized,
        "payment_terms": str(data.get("paymentTerms", "")),
        "delivery_timeline": str(data.get("deliveryTimeline", "")),
        "notes": str(data.get("notes", "")), "terms": str(data.get("terms", "")),
        "subtotal": money(subtotal), "discount_total": money(discount_total),
        "taxable_total": money(taxable_total), "tax_total": money(tax_total),
        "grand_total": money(taxable_total + tax_total),
    }
    return result, None

def serialize(q):
    return {
        "id": q.id, "number": q.number, "status": q.status,
        "issueDate": date_iso(q.issue_date),
        "validUntil": date_iso(q.valid_until),
        "currency": q.currency, "reference": q.reference,
        "company": q.company, "client": q.client, "items": q.items,
        "paymentTerms": q.payment_terms, "deliveryTimeline": q.delivery_timeline,
        "notes": q.notes, "terms": q.terms,
        "totals": {
            "subtotal": float(q.subtotal), "discountTotal": float(q.discount_total),
            "taxableTotal": float(q.taxable_total), "taxTotal": float(q.tax_total),
            "grandTotal": float(q.grand_total),
        },
        "subtotal": float(q.subtotal), "discountTotal": float(q.discount_total),
        "taxableTotal": float(q.taxable_total), "taxTotal": float(q.tax_total),
        "grandTotal": float(q.grand_total),
        "createdAt": q.created_at.isoformat(), "updatedAt": q.updated_at.isoformat(),
    }

@csrf_protect
@require_http_methods(["GET", "POST"])
def quotation_collection(request):
    if request.method == "GET":
        return JsonResponse({"results": [serialize(q) for q in Quotation.objects.all()]})
    try:
        data = parse_body(request)
    except ValueError as exc:
        return JsonResponse({"detail": str(exc)}, status=400)
    result, errors = validate_and_calculate(data)
    if errors:
        return JsonResponse({"errors": errors}, status=400)
    qid = str(data.get("id") or result["number"])
    if Quotation.objects.filter(pk=qid).exists():
        return JsonResponse({"detail": "Quotation ID already exists. Use PUT to update it."}, status=409)
    if Quotation.objects.filter(number=result["number"]).exists():
        return JsonResponse({"errors": {"number": "Quotation number already exists."}}, status=400)
    q = Quotation.objects.create(id=qid, **result)
    return JsonResponse(serialize(q), status=201)

@csrf_protect
@require_http_methods(["GET", "PUT", "PATCH", "DELETE"])
def quotation_detail(request, quotation_id):
    try:
        q = Quotation.objects.get(pk=quotation_id)
    except Quotation.DoesNotExist:
        return JsonResponse({"detail": "Quotation not found."}, status=404)
    if request.method == "GET":
        return JsonResponse(serialize(q))
    if request.method == "DELETE":
        if q.status == "SENT":
            return JsonResponse({"detail": "Sent quotations cannot be deleted."}, status=400)
        q.delete()
        return HttpResponse(status=204)
    try:
        data = parse_body(request)
    except ValueError as exc:
        return JsonResponse({"detail": str(exc)}, status=400)
    merged = serialize(q)
    merged.update(data)
    # Protect status from arbitrary edits; submission has its own endpoint.
    merged["status"] = q.status
    result, errors = validate_and_calculate(merged)
    if errors:
        return JsonResponse({"errors": errors}, status=400)
    for field, value in result.items():
        setattr(q, field, value)
    q.save()
    return JsonResponse(serialize(q))

@csrf_protect
@require_http_methods(["POST"])
def submit_quotation(request, quotation_id):
    try:
        q = Quotation.objects.get(pk=quotation_id)
    except Quotation.DoesNotExist:
        return JsonResponse({"detail": "Quotation not found."}, status=404)
    if q.status != "DRAFT":
        return JsonResponse({"detail": f"Only draft quotations can be submitted. Current status: {q.status}."}, status=400)
    result, errors = validate_and_calculate(serialize(q))
    if errors:
        return JsonResponse({"errors": errors}, status=400)
    q.status = "SENT"
    q.save(update_fields=["status", "updated_at"])
    return JsonResponse(serialize(q))
