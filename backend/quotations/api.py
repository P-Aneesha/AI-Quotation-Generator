import json
import logging
import re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from functools import wraps

from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods

from .ai_service import (
    AIServiceError,
    VALID_CURRENCIES,
    VALID_TEMPLATES,
    apply_operations_to_payload,
    generate_quotation_draft,
    get_ai_status,
    run_global_chat,
    run_quotation_chat,
)
from .models import (
    ChatMessage,
    Client,
    CompanyProfile,
    LineItem,
    Notification,
    Quotation,
    QuotationRevision,
    TermsSnippet,
)
from .pdf_export import export_quotation_pdf_response

logger = logging.getLogger("quotations.api")
User = get_user_model()
CENT = Decimal("0.01")

TEMPLATE_CATALOG = [
    {
        "id": "classic",
        "name": "Classic",
        "tagline": "Timeless black & white business format",
        "description": "Traditional single-column layout with crisp serif heading, bordered ledger table, and structured signature block.",
        "badge": "Traditional",
        "hasLogoSlot": True,
        "hasSignatureSlot": True,
        "accent": "#111827",
        "features": ["Monochrome B&W", "Single Column", "Print Classic"],
    },
    {
        "id": "modern",
        "name": "Modern",
        "tagline": "Vibrant indigo-violet header with top-right logo",
        "description": "Contemporary SaaS proposal aesthetic featuring a bold gradient header bar, top-right logo badge, and clean card strips.",
        "badge": "Most Popular",
        "hasLogoSlot": True,
        "hasSignatureSlot": True,
        "accent": "#4f46e5",
        "features": ["Gradient Header", "Logo Top-Right", "Modern Sans"],
    },
    {
        "id": "minimal",
        "name": "Minimal",
        "tagline": "Generous whitespace and whisper-thin dividers",
        "description": "Editorial, ultra-clean aesthetic that keeps the spotlight on scope, pricing clarity, and refined typography.",
        "badge": "Editorial",
        "hasLogoSlot": True,
        "hasSignatureSlot": True,
        "accent": "#64748b",
        "features": ["Airy Whitespace", "Thin Rules", "Elegant"],
    },
    {
        "id": "bold",
        "name": "Bold",
        "tagline": "High-impact dark hero with prominent grand total",
        "description": "Executive-ready presentation with deep navy contrast, strong indigo accents, and an unmistakable hero total callout.",
        "badge": "High Impact",
        "hasLogoSlot": True,
        "hasSignatureSlot": True,
        "accent": "#0f172a",
        "features": ["Strong Contrast", "Hero Grand Total", "Executive"],
    },
    {
        "id": "corporate",
        "name": "Corporate",
        "tagline": "Polished formal layout for established businesses",
        "description": "Professional monochrome presentation with structured party details, a ledger-style table, and a restrained signature area.",
        "badge": "Professional",
        "hasLogoSlot": True,
        "hasSignatureSlot": True,
        "accent": "#334155",
        "features": ["Formal Layout", "Ledger Table", "Business Ready"],
    },
    {
        "id": "creative",
        "name": "Creative",
        "tagline": "Energetic presentation for agencies and studios",
        "description": "Expressive dark-hero proposal with high-contrast totals and vivid accent cards for creative teams and campaigns.",
        "badge": "Creative",
        "hasLogoSlot": True,
        "hasSignatureSlot": True,
        "accent": "#7c3aed",
        "features": ["Accent Cards", "Bold Hero", "Agency Style"],
    },
]


def api_login_required(view_func):
    @wraps(view_func)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({"detail": "Authentication required."}, status=401)
        return view_func(request, *args, **kwargs)

    return wrapped


def money(value) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def parse_body(request) -> dict:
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


def date_iso(value) -> str:
    if isinstance(value, date):
        return value.isoformat()
    return str(value) if value else ""


def get_or_create_profile(user) -> CompanyProfile:
    cp, _ = CompanyProfile.objects.get_or_create(
        user=user,
        defaults={
            "email": user.email or "",
            "user_role": "Workspace Owner",
            "default_currency": "USD",
            "number_prefix": f"QT-{date.today().year}-",
            "next_number_seq": 1001,
        },
    )
    return cp


def generate_next_number(user) -> str:
    cp = get_or_create_profile(user)
    prefix = (cp.number_prefix or f"QT-{date.today().year}-").strip()
    seq = int(cp.next_number_seq or 1001)
    while Quotation.objects.filter(number=f"{prefix}{seq}").exists() or Quotation.objects.filter(pk=f"{prefix}{seq}").exists():
        seq += 1
    return f"{prefix}{seq}"


def bump_sequence_if_matching(cp: CompanyProfile, number: str):
    match = re.search(r"(\d+)$", number or "")
    if match:
        n = int(match.group(1))
        if n >= (cp.next_number_seq or 1001):
            cp.next_number_seq = n + 1
            cp.save(update_fields=["next_number_seq", "updated_at"])


def create_notification(user, title: str, message: str = "", icon: str = "bi-info-circle-fill", color: str = "#4f46e5"):
    Notification.objects.create(
        owner=user,
        title=title[:160],
        message=message,
        icon=icon[:60],
        color=color[:24],
        unread=True,
    )


def serialize_user(user) -> dict:
    full_name = f"{user.first_name} {user.last_name}".strip() or user.username
    return {
        "id": user.id,
        "name": full_name,
        "email": user.email,
        "username": user.username,
    }


def serialize_company_profile(cp: CompanyProfile) -> dict:
    user = cp.user
    full_name = f"{user.first_name} {user.last_name}".strip() or user.username
    logo_url = cp.logo.url if cp.logo else ""
    sig_url = cp.signature.url if cp.signature else ""
    return {
        "name": cp.name,
        "address": cp.address,
        "email": cp.email,
        "phone": cp.phone,
        "taxId": cp.tax_id,
        "website": cp.website,
        "defaultCurrency": cp.default_currency,
        "defaultTaxPct": float(cp.default_tax_pct),
        "defaultValidityDays": int(cp.default_validity_days),
        "defaultPaymentTerms": cp.default_payment_terms,
        "defaultDeliveryTimeline": cp.default_delivery_timeline,
        "defaultNotes": cp.default_notes,
        "defaultTerms": cp.default_terms,
        "numberPrefix": cp.number_prefix,
        "nextNumberSeq": int(cp.next_number_seq),
        "autoSaveDrafts": bool(cp.auto_save_drafts),
        "userName": full_name,
        "userRole": cp.user_role or "Workspace Owner",
        "userEmail": user.email,
        "logoDataUrl": logo_url,
        "signatureDataUrl": sig_url,
        "logoUrl": logo_url,
        "signatureUrl": sig_url,
    }


def serialize_client(c: Client) -> dict:
    return {
        "id": str(c.id),
        "name": c.name,
        "contactPerson": c.contact_person,
        "email": c.email,
        "phone": c.phone,
        "address": c.address,
        "createdAt": c.created_at.isoformat(),
        "updatedAt": c.updated_at.isoformat(),
    }


def serialize_term(t: TermsSnippet) -> dict:
    return {
        "id": str(t.id),
        "name": t.name,
        "content": t.content,
        "updatedAt": t.updated_at.isoformat(),
    }


def serialize_notification(n: Notification) -> dict:
    return {
        "id": str(n.id),
        "title": n.title,
        "message": n.message,
        "icon": n.icon,
        "color": n.color,
        "unread": n.unread,
        "time": n.created_at.strftime("%d %b %Y, %H:%M"),
        "createdAt": n.created_at.isoformat(),
    }


def serialize_chat_message(msg: ChatMessage) -> dict:
    return {
        "id": str(msg.id),
        "role": msg.role,
        "text": msg.content,
        "content": msg.content,
        "badge": msg.badge or "",
        "timestamp": msg.created_at.isoformat(),
    }


def serialize_quotation(q: Quotation) -> dict:
    company = q.company or {}
    logo_url = q.logo_url or company.get("logoDataUrl") or company.get("logo") or ""
    sig_url = q.signature_url or company.get("signatureDataUrl") or company.get("signature") or ""
    return {
        "id": q.id,
        "number": q.number,
        "status": q.status,
        "templateId": q.template_id or "modern",
        "issueDate": date_iso(q.issue_date),
        "validUntil": date_iso(q.valid_until),
        "currency": q.currency,
        "reference": q.reference,
        "company": company,
        "client": q.client or {},
        "items": q.items or [],
        "paymentTerms": q.payment_terms,
        "deliveryTimeline": q.delivery_timeline,
        "notes": q.notes,
        "terms": q.terms,
        "logoDataUrl": logo_url,
        "signatureDataUrl": sig_url,
        "totals": {
            "subtotal": float(q.subtotal),
            "discountTotal": float(q.discount_total),
            "taxableTotal": float(q.taxable_total),
            "taxTotal": float(q.tax_total),
            "grandTotal": float(q.grand_total),
        },
        "subtotal": float(q.subtotal),
        "discountTotal": float(q.discount_total),
        "taxableTotal": float(q.taxable_total),
        "taxTotal": float(q.tax_total),
        "grandTotal": float(q.grand_total),
        "createdAt": q.created_at.isoformat(),
        "updatedAt": q.updated_at.isoformat(),
    }


def sync_line_items_table(quotation: Quotation, normalized_items: list[dict]):
    """Keep the normalized quotation_line_items table in sync with Quotation.items."""
    LineItem.objects.filter(quotation=quotation).delete()
    rows = []
    for idx, it in enumerate(normalized_items):
        rows.append(
            LineItem(
                quotation=quotation,
                sort_order=idx,
                description=str(it.get("description") or "").strip(),
                quantity=money(it.get("quantity", 1)),
                unit_price=money(it.get("unitPrice", 0)),
                discount_pct=money(it.get("discountPct", 0)),
                tax_pct=money(it.get("taxPct", 0)),
            )
        )
    if rows:
        LineItem.objects.bulk_create(rows)


def record_revision(quotation: Quotation, user, source: str, summary: str):
    QuotationRevision.objects.create(
        quotation=quotation,
        actor=user,
        source=source[:20],
        summary=summary[:255],
        snapshot=serialize_quotation(quotation),
    )


def validate_and_calculate(data: dict, allow_blank_draft: bool = False):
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

    if issue_date and valid_until and valid_until < issue_date:
        errors["validUntil"] = "Due date cannot be before issue date."

    if not number:
        errors["number"] = "Quotation number is required."
    if not allow_blank_draft:
        if not isinstance(client, dict) or not str(client.get("name", "")).strip():
            errors["client.name"] = "Client name is required."
        if not isinstance(company, dict) or not str(company.get("name", "")).strip():
            errors["company.name"] = "Company name is required."
    if not isinstance(client, dict):
        client = {}
    if not isinstance(company, dict):
        company = {}

    if not isinstance(items, list) or not items:
        errors["items"] = "At least one line item is required."
        items = []

    normalized = []
    subtotal = Decimal("0")
    discount_total = Decimal("0")
    taxable_total = Decimal("0")
    tax_total = Decimal("0")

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
            if not qty.is_finite() or qty <= 0:
                raise ValueError("Quantity must be greater than zero.")
            if not price.is_finite() or price < 0:
                raise ValueError("Unit price cannot be negative.")
            if not disc.is_finite() or disc < 0 or disc > 100:
                raise ValueError("Discount must be between 0 and 100.")
            if not tax.is_finite() or tax < 0 or tax > 100:
                raise ValueError("Tax must be between 0 and 100.")
            if not desc and not allow_blank_draft:
                raise ValueError("Item description is required.")
        except (InvalidOperation, ValueError) as exc:
            errors[f"items[{idx}]"] = str(exc) or "Invalid numeric value."
            continue

        gross = money(qty * price)
        discount = money(gross * disc / Decimal("100"))
        before_tax = money(gross - discount)
        tax_amount = money(before_tax * tax / Decimal("100"))
        line_total = money(before_tax + tax_amount)
        norm_item = {
            **item,
            "id": str(item.get("id") or f"li_{idx + 1}"),
            "description": desc,
            "quantity": float(qty),
            "unitPrice": float(price),
            "discountPct": float(disc),
            "taxPct": float(tax),
            "gross": float(gross),
            "discountAmount": float(discount),
            "beforeTax": float(before_tax),
            "taxAmount": float(tax_amount),
            "total": float(line_total),
        }
        normalized.append(norm_item)
        subtotal += gross
        discount_total += discount
        taxable_total += before_tax
        tax_total += tax_amount

    status = str(data.get("status", "DRAFT")).upper()
    if status not in dict(Quotation.STATUS_CHOICES):
        errors["status"] = "Invalid quotation status."

    currency = str(data.get("currency") or "USD").upper()
    if currency not in VALID_CURRENCIES and (len(currency) != 3 or not currency.isalpha()):
        errors["currency"] = "Currency must be a valid 3-letter currency code."

    template_id = str(data.get("templateId") or data.get("template_id") or "modern").lower()
    if template_id not in VALID_TEMPLATES:
        template_id = "modern"

    if errors:
        return None, errors

    logo_url = str(data.get("logoDataUrl") or company.get("logoDataUrl") or company.get("logo") or "").strip()
    sig_url = str(data.get("signatureDataUrl") or company.get("signatureDataUrl") or company.get("signature") or "").strip()
    # Prevent giant inline base64 blobs in DB JSON columns; uploaded files use /media/ URLs.
    if logo_url.startswith("data:") and len(logo_url) > 2000:
        logo_url = ""
    if sig_url.startswith("data:") and len(sig_url) > 2000:
        sig_url = ""

    result = {
        "number": number,
        "status": status,
        "template_id": template_id,
        "issue_date": issue_date,
        "valid_until": valid_until,
        "currency": currency,
        "reference": str(data.get("reference", "")).strip()[:160],
        "company": company,
        "client": client,
        "items": normalized,
        "payment_terms": str(data.get("paymentTerms", "")).strip(),
        "delivery_timeline": str(data.get("deliveryTimeline", "")).strip(),
        "notes": str(data.get("notes", "")).strip(),
        "terms": str(data.get("terms", "")).strip(),
        "logo_url": logo_url[:500],
        "signature_url": sig_url[:500],
        "subtotal": money(subtotal),
        "discount_total": money(discount_total),
        "taxable_total": money(taxable_total),
        "tax_total": money(tax_total),
        "grand_total": money(taxable_total + tax_total),
    }
    return result, None


# ==============================================================================
# AUTHENTICATION ENDPOINTS
# ==============================================================================

@csrf_protect
@require_http_methods(["POST"])
def auth_register(request):
    try:
        data = parse_body(request)
    except ValueError as exc:
        return JsonResponse({"detail": str(exc)}, status=400)

    name = str(data.get("name", "")).strip()
    company_name = str(data.get("company", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))

    if len(name) < 2:
        return JsonResponse({"detail": "Enter your full name (at least 2 characters)."}, status=400)
    try:
        validate_email(email)
    except DjangoValidationError:
        return JsonResponse({"detail": "Enter a valid email address."}, status=400)

    if User.objects.filter(email__iexact=email).exists() or User.objects.filter(username__iexact=email).exists():
        return JsonResponse({"detail": "An account with this email already exists. Please sign in instead."}, status=409)

    try:
        validate_password(password)
    except DjangoValidationError as exc:
        return JsonResponse({"detail": " ".join(exc.messages)}, status=400)

    parts = name.split(None, 1)
    first_name = parts[0][:150]
    last_name = parts[1][:150] if len(parts) > 1 else ""

    with transaction.atomic():
        user = User.objects.create_user(
            username=email,
            email=email,
            password=password,
            first_name=first_name,
            last_name=last_name,
        )
        CompanyProfile.objects.create(
            user=user,
            name=company_name,
            email=email,
            user_role="Workspace Owner",
            default_currency="USD",
            number_prefix=f"QT-{date.today().year}-",
            next_number_seq=1001,
        )
        create_notification(
            user,
            title="Welcome to QuoteFlow AI",
            message="Complete your Company Profile to prefill details on every new quotation.",
            icon="bi-stars",
            color="#4f46e5",
        )

    login(request, user)
    return JsonResponse({"user": serialize_user(user)}, status=201)


@csrf_protect
@require_http_methods(["POST"])
def auth_login(request):
    try:
        data = parse_body(request)
    except ValueError as exc:
        return JsonResponse({"detail": str(exc)}, status=400)

    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))
    remember = bool(data.get("remember", True))

    if not email or not password:
        return JsonResponse({"detail": "Enter your email address and password."}, status=400)

    matched_user = User.objects.filter(email__iexact=email).first()
    username = matched_user.username if matched_user else email
    user = authenticate(request, username=username, password=password)
    if user is None:
        return JsonResponse({"detail": "Invalid email address or password."}, status=401)

    login(request, user)
    if remember:
        request.session.set_expiry(60 * 60 * 24 * 14)
    else:
        request.session.set_expiry(0)

    get_or_create_profile(user)
    return JsonResponse({"user": serialize_user(user)})


@csrf_protect
@require_http_methods(["POST"])
def auth_logout(request):
    logout(request)
    return JsonResponse({"ok": True})


@require_http_methods(["GET"])
def auth_me(request):
    if not request.user.is_authenticated:
        return JsonResponse({"authenticated": False, "user": None}, status=401)
    return JsonResponse({"authenticated": True, "user": serialize_user(request.user)})


# ==============================================================================
# WORKSPACE, PROFILE, SETTINGS, CLIENTS, TERMS, NOTIFICATIONS, TEMPLATES
# ==============================================================================

@require_http_methods(["GET"])
def templates_list(request):
    return JsonResponse({"results": TEMPLATE_CATALOG})


@require_http_methods(["GET"])
@api_login_required
def ai_status_view(request):
    return JsonResponse(get_ai_status())


@require_http_methods(["GET"])
@api_login_required
def workspace_bootstrap(request):
    cp = get_or_create_profile(request.user)
    quotations = Quotation.objects.filter(owner=request.user).order_by("-updated_at")
    clients = Client.objects.filter(owner=request.user).order_by("-updated_at")
    terms = TermsSnippet.objects.filter(owner=request.user).order_by("name", "id")
    notifications = Notification.objects.filter(owner=request.user).order_by("-created_at")[:20]

    return JsonResponse(
        {
            "user": serialize_user(request.user),
            "companyProfile": serialize_company_profile(cp),
            "settings": {
                "numberPrefix": cp.number_prefix,
                "nextNumberSeq": int(cp.next_number_seq),
                "autoSaveDrafts": bool(cp.auto_save_drafts),
                "nextNumber": generate_next_number(request.user),
            },
            "clients": [serialize_client(c) for c in clients],
            "quotations": [serialize_quotation(q) for q in quotations],
            "termsLibrary": [serialize_term(t) for t in terms],
            "notifications": [serialize_notification(n) for n in notifications],
            "templates": TEMPLATE_CATALOG,
            "aiStatus": get_ai_status(),
        }
    )


@csrf_protect
@require_http_methods(["GET", "PUT", "PATCH"])
@api_login_required
def company_profile_view(request):
    cp = get_or_create_profile(request.user)
    if request.method == "GET":
        return JsonResponse(serialize_company_profile(cp))

    try:
        data = parse_body(request)
    except ValueError as exc:
        return JsonResponse({"detail": str(exc)}, status=400)

    if "name" in data:
        cp.name = str(data["name"]).strip()[:255]
    if "address" in data:
        cp.address = str(data["address"]).strip()
    if "email" in data:
        em = str(data["email"]).strip()
        if em:
            try:
                validate_email(em)
            except DjangoValidationError:
                return JsonResponse({"detail": "Enter a valid company email address."}, status=400)
        cp.email = em
    if "phone" in data:
        cp.phone = str(data["phone"]).strip()[:30]
    if "taxId" in data:
        cp.tax_id = str(data["taxId"]).strip()[:100]
    if "website" in data:
        cp.website = str(data["website"]).strip()[:255]
    if "userRole" in data:
        cp.user_role = str(data["userRole"]).strip()[:120]
    if "defaultCurrency" in data:
        cur = str(data["defaultCurrency"]).strip().upper()
        if cur in VALID_CURRENCIES:
            cp.default_currency = cur
    if "defaultTaxPct" in data:
        try:
            tax = Decimal(str(data["defaultTaxPct"]))
            if not tax.is_finite() or tax < 0 or tax > 100:
                raise ValueError
            cp.default_tax_pct = money(tax)
        except (InvalidOperation, ValueError):
            return JsonResponse({"detail": "Default tax percentage must be between 0 and 100."}, status=400)
    if "defaultValidityDays" in data:
        try:
            days = int(data["defaultValidityDays"])
            if days < 1 or days > 365:
                raise ValueError
            cp.default_validity_days = days
        except (ValueError, TypeError):
            return JsonResponse({"detail": "Validity days must be between 1 and 365."}, status=400)
    if "defaultPaymentTerms" in data:
        cp.default_payment_terms = str(data["defaultPaymentTerms"]).strip()
    if "defaultDeliveryTimeline" in data:
        cp.default_delivery_timeline = str(data["defaultDeliveryTimeline"]).strip()
    if "defaultNotes" in data:
        cp.default_notes = str(data["defaultNotes"]).strip()
    if "defaultTerms" in data:
        cp.default_terms = str(data["defaultTerms"]).strip()
    if "numberPrefix" in data:
        prefix = str(data["numberPrefix"]).strip()[:40]
        if prefix:
            cp.number_prefix = prefix
    if "autoSaveDrafts" in data:
        cp.auto_save_drafts = bool(data["autoSaveDrafts"])

    if "userName" in data:
        uname = str(data["userName"]).strip()
        if uname:
            parts = uname.split(None, 1)
            request.user.first_name = parts[0][:150]
            request.user.last_name = parts[1][:150] if len(parts) > 1 else ""
            request.user.save(update_fields=["first_name", "last_name"])

    cp.save()
    return JsonResponse(serialize_company_profile(cp))


@csrf_protect
@require_http_methods(["GET", "POST"])
@api_login_required
def client_collection(request):
    if request.method == "GET":
        clients = Client.objects.filter(owner=request.user).order_by("-updated_at")
        return JsonResponse({"results": [serialize_client(c) for c in clients]})

    try:
        data = parse_body(request)
    except ValueError as exc:
        return JsonResponse({"detail": str(exc)}, status=400)

    name = str(data.get("name", "")).strip()
    if not name:
        return JsonResponse({"detail": "Client name is required."}, status=400)

    email = str(data.get("email", "")).strip()
    if email:
        try:
            validate_email(email)
        except DjangoValidationError:
            return JsonResponse({"detail": "Enter a valid client email address."}, status=400)

    client = Client.objects.create(
        owner=request.user,
        name=name[:255],
        contact_person=str(data.get("contactPerson", "")).strip()[:160],
        email=email,
        phone=str(data.get("phone", "")).strip()[:40],
        address=str(data.get("address", "")).strip(),
    )
    return JsonResponse(serialize_client(client), status=201)


@csrf_protect
@require_http_methods(["GET", "PUT", "PATCH", "DELETE"])
@api_login_required
def client_detail(request, client_id):
    client = Client.objects.filter(pk=client_id, owner=request.user).first()
    if not client:
        return JsonResponse({"detail": "Client not found."}, status=404)

    if request.method == "GET":
        return JsonResponse(serialize_client(client))

    if request.method == "DELETE":
        client.delete()
        return HttpResponse(status=204)

    try:
        data = parse_body(request)
    except ValueError as exc:
        return JsonResponse({"detail": str(exc)}, status=400)

    if "name" in data:
        name = str(data["name"]).strip()
        if not name:
            return JsonResponse({"detail": "Client name is required."}, status=400)
        client.name = name[:255]
    if "contactPerson" in data:
        client.contact_person = str(data["contactPerson"]).strip()[:160]
    if "email" in data:
        em = str(data["email"]).strip()
        if em:
            try:
                validate_email(em)
            except DjangoValidationError:
                return JsonResponse({"detail": "Enter a valid client email address."}, status=400)
        client.email = em
    if "phone" in data:
        client.phone = str(data["phone"]).strip()[:40]
    if "address" in data:
        client.address = str(data["address"]).strip()

    client.save()
    return JsonResponse(serialize_client(client))


@csrf_protect
@require_http_methods(["GET", "POST"])
@api_login_required
def terms_collection(request):
    if request.method == "GET":
        items = TermsSnippet.objects.filter(owner=request.user).order_by("name", "id")
        return JsonResponse({"results": [serialize_term(t) for t in items]})

    try:
        data = parse_body(request)
    except ValueError as exc:
        return JsonResponse({"detail": str(exc)}, status=400)

    name = str(data.get("name", "")).strip()
    content = str(data.get("content", "")).strip()
    if not name or not content:
        return JsonResponse({"detail": "Both name and terms content are required."}, status=400)

    snippet = TermsSnippet.objects.create(owner=request.user, name=name[:160], content=content)
    return JsonResponse(serialize_term(snippet), status=201)


@csrf_protect
@require_http_methods(["DELETE"])
@api_login_required
def terms_detail(request, term_id):
    snippet = TermsSnippet.objects.filter(pk=term_id, owner=request.user).first()
    if not snippet:
        return JsonResponse({"detail": "Terms snippet not found."}, status=404)
    snippet.delete()
    return HttpResponse(status=204)


@require_http_methods(["GET"])
@api_login_required
def notifications_list(request):
    items = Notification.objects.filter(owner=request.user).order_by("-created_at")[:20]
    return JsonResponse({"results": [serialize_notification(n) for n in items]})


@csrf_protect
@require_http_methods(["POST"])
@api_login_required
def notifications_read_all(request):
    Notification.objects.filter(owner=request.user, unread=True).update(unread=False)
    return JsonResponse({"ok": True})


# ==============================================================================
# QUOTATIONS CRUD & WORKFLOW
# ==============================================================================

@csrf_protect
@require_http_methods(["GET", "POST"])
@api_login_required
def quotation_collection(request):
    if request.method == "GET":
        qs = Quotation.objects.filter(owner=request.user).order_by("-updated_at")
        return JsonResponse({"results": [serialize_quotation(q) for q in qs]})

    try:
        data = parse_body(request)
    except ValueError as exc:
        return JsonResponse({"detail": str(exc)}, status=400)

    if not data.get("number"):
        data["number"] = generate_next_number(request.user)

    result, errors = validate_and_calculate(data, allow_blank_draft=bool(data.get("isDraft")))
    if errors:
        return JsonResponse({"errors": errors, "detail": "Please fix the highlighted quotation fields."}, status=400)

    qid = str(data.get("id") or result["number"]).strip()[:80]
    if Quotation.objects.filter(pk=qid).exists():
        return JsonResponse({"detail": "Quotation ID already exists. Use PUT to update it."}, status=409)
    if Quotation.objects.filter(number=result["number"]).exists():
        return JsonResponse({"errors": {"number": "Quotation number already exists."}, "detail": "Quotation number already exists."}, status=409)

    try:
        with transaction.atomic():
            q = Quotation.objects.create(id=qid, owner=request.user, **result)
            sync_line_items_table(q, result["items"])
            cp = get_or_create_profile(request.user)
            bump_sequence_if_matching(cp, q.number)
            record_revision(q, request.user, "ui", "Quotation created")
    except IntegrityError:
        return JsonResponse({"detail": "A quotation with that ID or number already exists."}, status=409)

    return JsonResponse(serialize_quotation(q), status=201)


@csrf_protect
@require_http_methods(["GET", "PUT", "PATCH", "DELETE"])
@api_login_required
def quotation_detail(request, quotation_id):
    q = Quotation.objects.filter(pk=quotation_id, owner=request.user).first()
    if not q:
        return JsonResponse({"detail": "Quotation not found."}, status=404)

    if request.method == "GET":
        return JsonResponse(serialize_quotation(q))

    if request.method == "DELETE":
        if q.status == "SENT":
            return JsonResponse({"detail": "Sent quotations cannot be deleted."}, status=400)
        q.delete()
        return HttpResponse(status=204)

    try:
        data = parse_body(request)
    except ValueError as exc:
        return JsonResponse({"detail": str(exc)}, status=400)

    merged = serialize_quotation(q)
    merged.update(data)
    # Prevent changing quotation primary key through payload
    merged["id"] = q.id

    result, errors = validate_and_calculate(merged, allow_blank_draft=bool(data.get("isDraft")))
    if errors:
        return JsonResponse({"errors": errors, "detail": "Please fix the highlighted quotation fields."}, status=400)

    if result["number"] != q.number and Quotation.objects.filter(number=result["number"]).exclude(pk=q.pk).exists():
        return JsonResponse({"errors": {"number": "Quotation number already exists."}, "detail": "Quotation number already exists."}, status=409)

    with transaction.atomic():
        for field, value in result.items():
            setattr(q, field, value)
        q.save()
        sync_line_items_table(q, result["items"])
        record_revision(q, request.user, "ui", "Quotation updated")

    return JsonResponse(serialize_quotation(q))


@csrf_protect
@require_http_methods(["POST"])
@api_login_required
def submit_quotation(request, quotation_id):
    q = Quotation.objects.filter(pk=quotation_id, owner=request.user).first()
    if not q:
        return JsonResponse({"detail": "Quotation not found."}, status=404)
    if q.status != "DRAFT":
        return JsonResponse({"detail": f"Only draft quotations can be submitted. Current status: {q.status}."}, status=400)

    result, errors = validate_and_calculate(serialize_quotation(q), allow_blank_draft=False)
    if errors:
        return JsonResponse({"errors": errors, "detail": "Complete all required fields before submitting."}, status=400)

    with transaction.atomic():
        q.status = "SENT"
        q.save(update_fields=["status", "updated_at"])
        record_revision(q, request.user, "submit", "Quotation submitted (SENT)")
        create_notification(
            request.user,
            title=f"{q.number} submitted",
            message=f"Status updated to SENT for {(q.client or {}).get('name') or 'client'}.",
            icon="bi-send-check-fill",
            color="#4f46e5",
        )
    return JsonResponse(serialize_quotation(q))


@csrf_protect
@require_http_methods(["POST"])
@api_login_required
def set_quotation_status(request, quotation_id):
    q = Quotation.objects.filter(pk=quotation_id, owner=request.user).first()
    if not q:
        return JsonResponse({"detail": "Quotation not found."}, status=404)

    try:
        data = parse_body(request)
    except ValueError as exc:
        return JsonResponse({"detail": str(exc)}, status=400)

    new_status = str(data.get("status", "")).strip().upper()
    if new_status not in dict(Quotation.STATUS_CHOICES):
        return JsonResponse({"detail": "Invalid status. Choose DRAFT, SENT, ACCEPTED, or REJECTED."}, status=400)

    with transaction.atomic():
        q.status = new_status
        q.save(update_fields=["status", "updated_at"])
        record_revision(q, request.user, "status", f"Status changed to {new_status}")
        color = {"ACCEPTED": "#10b981", "REJECTED": "#f43f5e", "SENT": "#4f46e5"}.get(new_status, "#64748b")
        create_notification(
            request.user,
            title=f"{q.number} marked {new_status}",
            message=f"Updated status for {(q.client or {}).get('name') or 'client'}.",
            icon="bi-check-circle-fill" if new_status == "ACCEPTED" else "bi-flag-fill",
            color=color,
        )
    return JsonResponse(serialize_quotation(q))


@csrf_protect
@require_http_methods(["POST"])
@api_login_required
def duplicate_quotation(request, quotation_id):
    orig = Quotation.objects.filter(pk=quotation_id, owner=request.user).first()
    if not orig:
        return JsonResponse({"detail": "Quotation not found."}, status=404)

    cp = get_or_create_profile(request.user)
    new_num = generate_next_number(request.user)
    today = date.today()
    valid_until = today + timedelta(days=int(cp.default_validity_days or 30))

    with transaction.atomic():
        clone = Quotation.objects.create(
            id=new_num,
            owner=request.user,
            number=new_num,
            status="DRAFT",
            template_id=orig.template_id,
            issue_date=today,
            valid_until=valid_until,
            currency=orig.currency,
            reference=orig.reference,
            company=orig.company,
            client=orig.client,
            items=orig.items,
            payment_terms=orig.payment_terms,
            delivery_timeline=orig.delivery_timeline,
            notes=orig.notes,
            terms=orig.terms,
            logo_url=orig.logo_url,
            signature_url=orig.signature_url,
            subtotal=orig.subtotal,
            discount_total=orig.discount_total,
            taxable_total=orig.taxable_total,
            tax_total=orig.tax_total,
            grand_total=orig.grand_total,
        )
        sync_line_items_table(clone, clone.items)
        bump_sequence_if_matching(cp, new_num)
        record_revision(clone, request.user, "duplicate", f"Duplicated from {orig.number}")

    return JsonResponse(serialize_quotation(clone), status=201)


@require_http_methods(["GET"])
@api_login_required
def quotation_history(request, quotation_id):
    q = Quotation.objects.filter(pk=quotation_id, owner=request.user).first()
    if not q:
        return JsonResponse({"detail": "Quotation not found."}, status=404)

    revs = QuotationRevision.objects.filter(quotation=q).select_related("actor").order_by("-created_at")[:30]
    return JsonResponse(
        {
            "results": [
                {
                    "id": r.id,
                    "source": r.source,
                    "summary": r.summary,
                    "actor": serialize_user(r.actor)["name"] if r.actor else "System",
                    "createdAt": r.created_at.isoformat(),
                }
                for r in revs
            ]
        }
    )


@require_http_methods(["GET"])
@api_login_required
def quotation_export_pdf(request, quotation_id):
    q = Quotation.objects.filter(pk=quotation_id, owner=request.user).first()
    if not q:
        return JsonResponse({"detail": "Quotation not found."}, status=404)
    return export_quotation_pdf_response(serialize_quotation(q), request=request)


# ==============================================================================
# REAL GROQ AI ENDPOINTS
# ==============================================================================

@csrf_protect
@require_http_methods(["GET", "POST", "DELETE"])
@api_login_required
def quotation_chat(request, quotation_id):
    q = Quotation.objects.filter(pk=quotation_id, owner=request.user).first()
    if not q:
        return JsonResponse({"detail": "Quotation not found."}, status=404)

    if request.method == "GET":
        msgs = ChatMessage.objects.filter(quotation=q).order_by("created_at", "id")
        return JsonResponse({"results": [serialize_chat_message(m) for m in msgs]})

    if request.method == "DELETE":
        ChatMessage.objects.filter(quotation=q).delete()
        return HttpResponse(status=204)

    try:
        data = parse_body(request)
    except ValueError as exc:
        return JsonResponse({"detail": str(exc)}, status=400)

    user_message = str(data.get("message", "")).strip()
    if not user_message:
        return JsonResponse({"detail": "Message cannot be empty."}, status=400)
    if len(user_message) > 4000:
        return JsonResponse({"detail": "Message is too long (maximum 4000 characters)."}, status=400)

    recent_qs = list(ChatMessage.objects.filter(quotation=q).order_by("-created_at", "-id")[:10])
    recent_qs.reverse()
    recent_history = [{"role": m.role, "content": m.content} for m in recent_qs]

    current_data = serialize_quotation(q)

    try:
        ai_resp = run_quotation_chat(current_data, user_message, recent_history)
    except AIServiceError as exc:
        return JsonResponse({"detail": exc.message}, status=exc.status_code)

    changes: list[str] = []
    badge = ai_resp.badge or ""
    reply_text = ai_resp.reply
    applied = False

    if ai_resp.operations:
        candidate, changes = apply_operations_to_payload(current_data, ai_resp.operations)
        if changes:
            result, errors = validate_and_calculate(candidate, allow_blank_draft=True)
            if errors:
                # Never save invalid AI changes!
                reply_text = (
                    f"{reply_text}\n\n(Note: Changes were not saved because validation failed: "
                    + "; ".join(f"{k}: {v}" for k, v in errors.items())
                    + ")"
                )
                badge = ""
            else:
                with transaction.atomic():
                    for field, value in result.items():
                        setattr(q, field, value)
                    q.save()
                    sync_line_items_table(q, result["items"])
                    record_revision(q, request.user, "ai", "; ".join(changes)[:255])
                    applied = True
                    if not badge:
                        badge = changes[0][:120]

    with transaction.atomic():
        user_msg_obj = ChatMessage.objects.create(
            quotation=q,
            owner=request.user,
            role="user",
            content=user_message,
        )
        asst_msg_obj = ChatMessage.objects.create(
            quotation=q,
            owner=request.user,
            role="assistant",
            content=reply_text,
            badge=badge[:160] if applied else "",
        )

    return JsonResponse(
        {
            "reply": reply_text,
            "badge": badge if applied else "",
            "applied": applied,
            "changes": changes if applied else [],
            "needsClarification": ai_resp.needsClarification,
            "followUpQuestions": ai_resp.followUpQuestions,
            "containsPriceEstimates": ai_resp.containsPriceEstimates,
            "userMessage": serialize_chat_message(user_msg_obj),
            "assistantMessage": serialize_chat_message(asst_msg_obj),
            "quotation": serialize_quotation(q),
        }
    )


@csrf_protect
@require_http_methods(["GET", "POST", "DELETE"])
@api_login_required
def global_ai_chat(request):
    if request.method == "GET":
        msgs = ChatMessage.objects.filter(owner=request.user, quotation__isnull=True).order_by("created_at", "id")
        return JsonResponse({"results": [serialize_chat_message(m) for m in msgs]})

    if request.method == "DELETE":
        ChatMessage.objects.filter(owner=request.user, quotation__isnull=True).delete()
        return HttpResponse(status=204)

    try:
        data = parse_body(request)
    except ValueError as exc:
        return JsonResponse({"detail": str(exc)}, status=400)

    user_message = str(data.get("message", "")).strip()
    if not user_message:
        return JsonResponse({"detail": "Message cannot be empty."}, status=400)

    recent_qs = list(
        ChatMessage.objects.filter(owner=request.user, quotation__isnull=True).order_by("-created_at", "-id")[:10]
    )
    recent_qs.reverse()
    recent_history = [{"role": m.role, "content": m.content} for m in recent_qs]

    try:
        ai_resp = run_global_chat(user_message, recent_history)
    except AIServiceError as exc:
        return JsonResponse({"detail": exc.message}, status=exc.status_code)

    with transaction.atomic():
        user_msg_obj = ChatMessage.objects.create(
            quotation=None,
            owner=request.user,
            role="user",
            content=user_message,
        )
        asst_msg_obj = ChatMessage.objects.create(
            quotation=None,
            owner=request.user,
            role="assistant",
            content=ai_resp.reply,
        )

    return JsonResponse(
        {
            "reply": ai_resp.reply,
            "badge": "",
            "applied": False,
            "needsClarification": ai_resp.needsClarification,
            "followUpQuestions": ai_resp.followUpQuestions,
            "containsPriceEstimates": ai_resp.containsPriceEstimates,
            "userMessage": serialize_chat_message(user_msg_obj),
            "assistantMessage": serialize_chat_message(asst_msg_obj),
        }
    )


@csrf_protect
@require_http_methods(["POST"])
@api_login_required
def ai_generate_quotation(request):
    try:
        data = parse_body(request)
    except ValueError as exc:
        return JsonResponse({"detail": str(exc)}, status=400)

    requirements = str(data.get("requirements") or data.get("prompt") or "").strip()
    if not requirements:
        return JsonResponse({"detail": "Please describe the quotation requirements first."}, status=400)
    if len(requirements) > 6000:
        return JsonResponse({"detail": "Requirements text is too long (maximum 6000 characters)."}, status=400)

    allow_estimates = bool(data.get("allowEstimates", False))
    save_draft = bool(data.get("saveDraft", False))
    cp = get_or_create_profile(request.user)
    defaults = serialize_company_profile(cp)

    try:
        generated = generate_quotation_draft(requirements, defaults, allow_estimates=allow_estimates)
    except AIServiceError as exc:
        return JsonResponse({"detail": exc.message}, status=exc.status_code)

    today = date.today()
    valid_until = today + timedelta(days=int(cp.default_validity_days or 30))
    currency = (generated.currency or cp.default_currency or "USD").upper()
    if currency not in VALID_CURRENCIES:
        currency = cp.default_currency or "USD"
    template_id = (generated.templateId or "modern").lower()
    if template_id not in VALID_TEMPLATES:
        template_id = "modern"

    client_dict = generated.client.model_dump(exclude_none=True) if generated.client else {}
    company_dict = {
        "name": cp.name,
        "address": cp.address,
        "email": cp.email,
        "phone": cp.phone,
        "taxId": cp.tax_id,
    }
    items_list = [
        {
            "id": f"li_ai_{i + 1}",
            "description": item.description,
            "quantity": float(item.quantity),
            "unitPrice": float(item.unitPrice),
            "discountPct": float(item.discountPct),
            "taxPct": float(item.taxPct),
            "priceSource": item.priceSource,
            "estimateRationale": item.estimateRationale,
        }
        for i, item in enumerate(generated.items)
    ]

    draft_payload = {
        "number": generate_next_number(request.user),
        "status": "DRAFT",
        "templateId": template_id,
        "issueDate": today.isoformat(),
        "validUntil": valid_until.isoformat(),
        "currency": currency,
        "reference": (generated.reference or "").strip(),
        "company": company_dict,
        "client": {
            "name": client_dict.get("name", ""),
            "contactPerson": client_dict.get("contactPerson", ""),
            "email": client_dict.get("email", ""),
            "phone": client_dict.get("phone", ""),
            "address": client_dict.get("address", ""),
        },
        "items": items_list,
        "paymentTerms": generated.paymentTerms or cp.default_payment_terms,
        "deliveryTimeline": generated.deliveryTimeline or cp.default_delivery_timeline,
        "notes": generated.notes or cp.default_notes,
        "terms": generated.terms or cp.default_terms,
        "logoDataUrl": cp.logo.url if cp.logo else "",
        "signatureDataUrl": cp.signature.url if cp.signature else "",
    }

    saved_quotation = None
    if save_draft and generated.ready and items_list:
        result, errors = validate_and_calculate(draft_payload, allow_blank_draft=True)
        if not errors:
            with transaction.atomic():
                q = Quotation.objects.create(id=result["number"], owner=request.user, **result)
                sync_line_items_table(q, result["items"])
                bump_sequence_if_matching(cp, q.number)
                record_revision(q, request.user, "ai", "Generated draft via Groq AI")
                saved_quotation = serialize_quotation(q)

    return JsonResponse(
        {
            "ready": generated.ready,
            "reply": generated.reply,
            "followUpQuestions": generated.followUpQuestions,
            "containsPriceEstimates": generated.containsPriceEstimates,
            "draft": draft_payload,
            "quotation": saved_quotation,
        }
    )
