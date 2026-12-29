"""Real Groq AI service for QuoteFlow AI.

All LLM calls run strictly on the backend using the GROQ_API_KEY environment
variable. Every structured response is validated with Pydantic before any
database mutation is allowed.
"""

from __future__ import annotations

import json
import logging
from decimal import Decimal, InvalidOperation
from typing import Any, Literal, Optional

from django.conf import settings
from groq import APIConnectionError, APIError, AuthenticationError, Groq, RateLimitError
from pydantic import BaseModel, Field, ValidationError, field_validator

logger = logging.getLogger("quotations.ai")

VALID_CURRENCIES = {"USD", "EUR", "INR", "GBP"}
VALID_TEMPLATES = {"classic", "modern", "minimal", "bold", "corporate", "creative"}


class AIServiceError(Exception):
    """Safe, user-facing error raised when Groq AI cannot complete a request."""

    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class LineItemEdit(BaseModel):
    description: Optional[str] = None
    quantity: Optional[float] = None
    unitPrice: Optional[float] = None
    discountPct: Optional[float] = None
    taxPct: Optional[float] = None
    priceSource: Optional[Literal["user_provided", "ai_estimate", "needs_confirmation"]] = None

    @field_validator("quantity")
    @classmethod
    def check_qty(cls, v):
        if v is not None and v <= 0:
            raise ValueError("Quantity must be greater than zero.")
        return v

    @field_validator("unitPrice")
    @classmethod
    def check_price(cls, v):
        if v is not None and v < 0:
            raise ValueError("Unit price cannot be negative.")
        return v

    @field_validator("discountPct", "taxPct")
    @classmethod
    def check_pct(cls, v):
        if v is not None and (v < 0 or v > 100):
            raise ValueError("Percentage must be between 0 and 100.")
        return v


class ClientPatch(BaseModel):
    name: Optional[str] = None
    contactPerson: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None


class CompanyPatch(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    taxId: Optional[str] = None


class QuotationOperation(BaseModel):
    op: Literal[
        "set_currency",
        "set_template",
        "set_reference",
        "set_issue_date",
        "set_valid_until",
        "set_payment_terms",
        "set_delivery_timeline",
        "set_notes",
        "append_note",
        "set_terms",
        "update_client",
        "update_company",
        "add_item",
        "update_item",
        "remove_item",
        "set_all_discounts",
        "set_all_tax",
    ]
    lineNumber: Optional[int] = Field(default=None, ge=1)
    value: Optional[Any] = None
    item: Optional[LineItemEdit] = None
    client: Optional[ClientPatch] = None
    company: Optional[CompanyPatch] = None


class QuotationAIResponse(BaseModel):
    reply: str = Field(..., min_length=1)
    badge: str = Field(default="", max_length=120)
    needsClarification: bool = False
    followUpQuestions: list[str] = Field(default_factory=list)
    containsPriceEstimates: bool = False
    operations: list[QuotationOperation] = Field(default_factory=list)


class GeneratedLineItem(BaseModel):
    description: str = Field(..., min_length=1)
    quantity: float = Field(default=1, gt=0)
    unitPrice: float = Field(default=0, ge=0)
    discountPct: float = Field(default=0, ge=0, le=100)
    taxPct: float = Field(default=0, ge=0, le=100)
    priceSource: Literal["user_provided", "ai_estimate", "needs_confirmation"] = "needs_confirmation"
    estimateRationale: str = ""


class GeneratedQuotationResponse(BaseModel):
    ready: bool = True
    reply: str = Field(..., min_length=1)
    followUpQuestions: list[str] = Field(default_factory=list)
    currency: Optional[str] = None
    templateId: Optional[str] = None
    reference: Optional[str] = None
    client: Optional[ClientPatch] = None
    items: list[GeneratedLineItem] = Field(default_factory=list)
    paymentTerms: str = ""
    deliveryTimeline: str = ""
    notes: str = ""
    terms: str = ""
    containsPriceEstimates: bool = False


def get_ai_status() -> dict[str, Any]:
    key = getattr(settings, "GROQ_API_KEY", "") or ""
    is_placeholder = (not key) or ("your_" in key.lower()) or ("placeholder" in key.lower()) or ("xxx" in key.lower())
    configured = bool(key) and not is_placeholder
    return {
        "configured": configured,
        "provider": "groq",
        "model": getattr(settings, "GROQ_MODEL", "llama-3.3-70b-versatile"),
    }


def _get_client() -> Groq:
    status = get_ai_status()
    if not status["configured"]:
        raise AIServiceError(
            "Groq AI is not configured yet. Please add a valid GROQ_API_KEY in backend/.env and restart Django.",
            status_code=503,
        )
    return Groq(api_key=settings.GROQ_API_KEY)


def _call_groq_json(messages: list[dict[str, str]], temperature: float = 0.2, max_tokens: int = 1800) -> dict[str, Any]:
    client = _get_client()
    model = getattr(settings, "GROQ_MODEL", "llama-3.3-70b-versatile")
    try:
        completion = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            response_format={"type": "json_object"},
        )
    except AuthenticationError as exc:
        logger.warning("Groq authentication failed: %s", type(exc).__name__)
        raise AIServiceError(
            "Groq API authentication failed. Please check GROQ_API_KEY in backend/.env.",
            status_code=503,
        )
    except RateLimitError as exc:
        logger.warning("Groq rate limit hit: %s", type(exc).__name__)
        raise AIServiceError(
            "Groq AI rate limit reached. Please wait a moment and try again.",
            status_code=429,
        )
    except APIConnectionError as exc:
        logger.warning("Groq connection error: %s", type(exc).__name__)
        raise AIServiceError(
            "Could not reach Groq AI service. Check your internet connection and try again.",
            status_code=502,
        )
    except APIError as exc:
        logger.warning("Groq API error (status=%s)", getattr(exc, "status_code", "unknown"))
        raise AIServiceError(
            "Groq AI returned an error while processing your request. Please try again.",
            status_code=502,
        )
    except Exception as exc:
        logger.exception("Unexpected Groq SDK error: %s", type(exc).__name__)
        raise AIServiceError("Unexpected AI service error. Please try again.", status_code=502)

    raw_text = ""
    try:
        raw_text = completion.choices[0].message.content or ""
        parsed = json.loads(raw_text)
        if not isinstance(parsed, dict):
            raise ValueError("Expected JSON object from AI.")
        return parsed
    except (IndexError, AttributeError, ValueError, TypeError) as exc:
        logger.warning("Failed to parse Groq JSON output: %s", type(exc).__name__)
        raise AIServiceError("AI returned an invalid structured response. Please rephrase and try again.", status_code=502)


def _quotation_context_json(quotation_dict: dict[str, Any]) -> str:
    safe = {
        "number": quotation_dict.get("number"),
        "status": quotation_dict.get("status"),
        "templateId": quotation_dict.get("templateId"),
        "issueDate": quotation_dict.get("issueDate"),
        "validUntil": quotation_dict.get("validUntil"),
        "currency": quotation_dict.get("currency"),
        "reference": quotation_dict.get("reference"),
        "company": quotation_dict.get("company") or {},
        "client": quotation_dict.get("client") or {},
        "items": [
            {
                "lineNumber": i + 1,
                "description": it.get("description", ""),
                "quantity": it.get("quantity", 0),
                "unitPrice": it.get("unitPrice", 0),
                "discountPct": it.get("discountPct", 0),
                "taxPct": it.get("taxPct", 0),
                "total": it.get("total", 0),
            }
            for i, it in enumerate(quotation_dict.get("items") or [])
        ],
        "paymentTerms": quotation_dict.get("paymentTerms", ""),
        "deliveryTimeline": quotation_dict.get("deliveryTimeline", ""),
        "notes": quotation_dict.get("notes", ""),
        "terms": quotation_dict.get("terms", ""),
        "totals": quotation_dict.get("totals") or {},
    }
    return json.dumps(safe, indent=2)


SYSTEM_PROMPT_QUOTATION_CHAT = """You are QuoteFlow AI, a senior quotation assistant inside a real business quotation generator application.
You help the user inspect, summarize, improve, estimate, and edit the currently selected quotation using real, structured operations.

STRICT RULES (never violate):
1. Return ONLY a valid JSON object matching the exact schema below.
2. NEVER invent fake client information (names, emails, phones, addresses). Only update client/company fields when the user explicitly provides them.
3. NEVER present invented prices as verified market prices.
   - If the user asks to add a line item WITHOUT giving a unitPrice and WITHOUT asking for an estimate, set needsClarification=true, ask for the unit price in followUpQuestions, and DO NOT emit an add_item operation with a guessed price.
   - If the user explicitly asks for a rough cost estimate, you MAY provide an indicative unitPrice, set priceSource="ai_estimate", set containsPriceEstimates=true, and clearly state in "reply" that it is an unverified rough AI estimate that the user must review and confirm.
4. For questions, summaries, suggestions, or advice (no edits requested), return "operations": [].
5. For professional wording improvements (descriptions, notes, terms, payment terms, delivery timeline), emit the matching operations with polished wording grounded in the user's real quotation data.
6. Line numbers are 1-based (matching lineNumber in the context).
7. Allowed currencies: USD, EUR, INR, GBP.
8. Allowed templateId values: classic, modern, minimal, bold, corporate, creative.
9. Never emit SQL, code, or unsupported operations.
10. If a requested edit is ambiguous or missing required data, ask a concise clarifying question and leave operations empty.

OUTPUT JSON SCHEMA:
{
  "reply": "Clear, helpful response to the user explaining what was done or answered.",
  "badge": "Short 2-5 word summary if edits were applied (e.g. 'Currency → EUR'), otherwise empty string.",
  "needsClarification": false,
  "followUpQuestions": [],
  "containsPriceEstimates": false,
  "operations": [
    // Supported op objects:
    // { "op": "set_currency", "value": "USD" | "EUR" | "INR" | "GBP" }
    // { "op": "set_template", "value": "classic" | "modern" | "minimal" | "bold" | "corporate" | "creative" }
    // { "op": "set_reference", "value": "..." }
    // { "op": "set_issue_date", "value": "YYYY-MM-DD" }
    // { "op": "set_valid_until", "value": "YYYY-MM-DD" }
    // { "op": "set_payment_terms", "value": "..." }
    // { "op": "set_delivery_timeline", "value": "..." }
    // { "op": "set_notes", "value": "..." }
    // { "op": "append_note", "value": "..." }
    // { "op": "set_terms", "value": "..." }
    // { "op": "update_client", "client": { "name"?: "...", "contactPerson"?: "...", "email"?: "...", "phone"?: "...", "address"?: "..." } }
    // { "op": "update_company", "company": { "name"?: "...", "email"?: "...", "phone"?: "...", "address"?: "...", "taxId"?: "..." } }
    // { "op": "add_item", "item": { "description": "...", "quantity": 1, "unitPrice": 0, "discountPct": 0, "taxPct": 0, "priceSource": "user_provided" | "ai_estimate" | "needs_confirmation" } }
    // { "op": "update_item", "lineNumber": 1, "item": { "description"?: "...", "quantity"?: 1, "unitPrice"?: 0, "discountPct"?: 0, "taxPct"?: 0, "priceSource"?: "..." } }
    // { "op": "remove_item", "lineNumber": 2 }
    // { "op": "set_all_discounts", "value": 10 }
    // { "op": "set_all_tax", "value": 18 }
  ]
}"""


def run_quotation_chat(
    quotation_dict: dict[str, Any],
    user_message: str,
    recent_history: list[dict[str, str]],
) -> QuotationAIResponse:
    messages: list[dict[str, str]] = [
        {"role": "system", "content": SYSTEM_PROMPT_QUOTATION_CHAT},
        {
            "role": "system",
            "content": f"ACTIVE QUOTATION CONTEXT:\n{_quotation_context_json(quotation_dict)}",
        },
    ]
    for msg in recent_history[-10:]:
        role = msg.get("role")
        content = (msg.get("content") or "").strip()
        if role in ("user", "assistant") and content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": user_message})

    raw = _call_groq_json(messages, temperature=0.2, max_tokens=1800)
    try:
        return QuotationAIResponse.model_validate(raw)
    except ValidationError as exc:
        logger.warning("Groq quotation response failed schema validation: %s", exc.error_count())
        raise AIServiceError(
            "AI produced an invalid edit structure and no changes were saved. Please try rephrasing your request.",
            status_code=502,
        )


SYSTEM_PROMPT_GLOBAL_CHAT = """You are QuoteFlow AI, a helpful business quotation assistant.
The user currently does not have a specific quotation selected for editing.
Answer questions about quotation writing, pricing structure, payment terms, GST/tax basics, scope definition, and how to prepare strong proposals.
NEVER invent fake client data or present guessed prices as verified market prices.
If the user asks to edit a specific quotation, remind them to open or create one first.

Return ONLY valid JSON:
{
  "reply": "Your clear, concise, practical response.",
  "badge": "",
  "needsClarification": false,
  "followUpQuestions": [],
  "containsPriceEstimates": false,
  "operations": []
}"""


def run_global_chat(user_message: str, recent_history: list[dict[str, str]]) -> QuotationAIResponse:
    messages: list[dict[str, str]] = [{"role": "system", "content": SYSTEM_PROMPT_GLOBAL_CHAT}]
    for msg in recent_history[-10:]:
        role = msg.get("role")
        content = (msg.get("content") or "").strip()
        if role in ("user", "assistant") and content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": user_message})

    raw = _call_groq_json(messages, temperature=0.35, max_tokens=1200)
    try:
        parsed = QuotationAIResponse.model_validate(raw)
        parsed.operations = []
        return parsed
    except ValidationError:
        raise AIServiceError("AI returned an invalid response format. Please try again.", status_code=502)


SYSTEM_PROMPT_GENERATE = """You are QuoteFlow AI, generating a real, structured draft business quotation from the user's requirements.

STRICT RULES:
1. Return ONLY a valid JSON object matching the schema below.
2. NEVER fabricate client names, emails, phones, or addresses. Only populate client fields explicitly stated by the user.
3. For line item pricing:
   - If the user provides a price, use it and set priceSource="user_provided".
   - If the user does NOT provide prices and did NOT ask for estimates, set unitPrice=0, priceSource="needs_confirmation", ready=false (or explain clearly in reply & followUpQuestions that prices need to be entered).
   - If the user explicitly asks for AI cost estimates, provide clearly labeled rough indicative unitPrice values, set priceSource="ai_estimate", estimateRationale explaining assumptions, and containsPriceEstimates=true. Never claim they are verified market prices.
4. Keep descriptions professional, concrete, and tailored to the user's actual request.
5. Allowed currencies: USD, EUR, INR, GBP. Allowed templateId: classic, modern, minimal, bold, corporate, creative.
6. If critical information (like scope of work or deliverables) is missing, set ready=false, leave items empty, and list concise clarifying questions in followUpQuestions.

OUTPUT JSON SCHEMA:
{
  "ready": true,
  "reply": "Explanation of the generated draft (and clear disclaimer if any prices are AI estimates or need confirmation).",
  "followUpQuestions": [],
  "currency": "USD",
  "templateId": "modern",
  "reference": "",
  "client": { "name": "", "contactPerson": "", "email": "", "phone": "", "address": "" },
  "items": [
    {
      "description": "Deliverable description",
      "quantity": 1,
      "unitPrice": 0,
      "discountPct": 0,
      "taxPct": 0,
      "priceSource": "user_provided" | "ai_estimate" | "needs_confirmation",
      "estimateRationale": ""
    }
  ],
  "paymentTerms": "",
  "deliveryTimeline": "",
  "notes": "",
  "terms": "",
  "containsPriceEstimates": false
}"""


def generate_quotation_draft(
    requirements: str,
    defaults: dict[str, Any],
    allow_estimates: bool = False,
) -> GeneratedQuotationResponse:
    context = {
        "defaultCurrency": defaults.get("defaultCurrency", "USD"),
        "defaultTaxPct": float(defaults.get("defaultTaxPct", 0) or 0),
        "defaultPaymentTerms": defaults.get("defaultPaymentTerms", ""),
        "defaultDeliveryTimeline": defaults.get("defaultDeliveryTimeline", ""),
        "defaultTerms": defaults.get("defaultTerms", ""),
        "allowAiCostEstimates": bool(allow_estimates),
    }
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT_GENERATE},
        {"role": "system", "content": f"COMPANY DEFAULTS:\n{json.dumps(context, indent=2)}"},
        {"role": "user", "content": requirements.strip()},
    ]
    raw = _call_groq_json(messages, temperature=0.25, max_tokens=2200)
    try:
        return GeneratedQuotationResponse.model_validate(raw)
    except ValidationError as exc:
        logger.warning("Groq generate quotation validation failed: %s", exc.error_count())
        raise AIServiceError(
            "AI generated an invalid quotation draft. Please add more detail and try again.",
            status_code=502,
        )


def _to_decimal_str(val: Any) -> float:
    try:
        return float(Decimal(str(val)))
    except (InvalidOperation, ValueError, TypeError):
        return 0.0


def apply_operations_to_payload(
    quotation_dict: dict[str, Any],
    operations: list[QuotationOperation],
) -> tuple[dict[str, Any], list[str]]:
    """Apply validated AI operations to an in-memory copy of quotation data.

    Returns (updated_dict, human_readable_changes).
    """
    updated = json.loads(json.dumps(quotation_dict))
    items = list(updated.get("items") or [])
    changes: list[str] = []

    for op in operations:
        kind = op.op

        if kind == "set_currency":
            code = str(op.value or "").strip().upper()
            if code in VALID_CURRENCIES:
                updated["currency"] = code
                changes.append(f"Currency set to {code}")

        elif kind == "set_template":
            tpl = str(op.value or "").strip().lower()
            if tpl in VALID_TEMPLATES:
                updated["templateId"] = tpl
                changes.append(f"Template switched to {tpl.title()}")

        elif kind == "set_reference":
            updated["reference"] = str(op.value or "").strip()[:160]
            changes.append("Reference updated")

        elif kind == "set_issue_date":
            updated["issueDate"] = str(op.value or "").strip()
            changes.append("Issue date updated")

        elif kind == "set_valid_until":
            updated["validUntil"] = str(op.value or "").strip()
            changes.append("Due date updated")

        elif kind == "set_payment_terms":
            updated["paymentTerms"] = str(op.value or "").strip()
            changes.append("Payment terms updated")

        elif kind == "set_delivery_timeline":
            updated["deliveryTimeline"] = str(op.value or "").strip()
            changes.append("Delivery timeline updated")

        elif kind == "set_notes":
            updated["notes"] = str(op.value or "").strip()
            changes.append("Notes updated")

        elif kind == "append_note":
            addition = str(op.value or "").strip()
            if addition:
                existing = (updated.get("notes") or "").strip()
                updated["notes"] = f"{existing}\n{addition}".strip() if existing else addition
                changes.append("Note added")

        elif kind == "set_terms":
            updated["terms"] = str(op.value or "").strip()
            changes.append("Terms & conditions updated")

        elif kind == "update_client" and op.client:
            client = dict(updated.get("client") or {})
            patch = op.client.model_dump(exclude_none=True)
            if patch:
                client.update({k: str(v).strip() for k, v in patch.items()})
                updated["client"] = client
                changes.append("Client details updated")

        elif kind == "update_company" and op.company:
            company = dict(updated.get("company") or {})
            patch = op.company.model_dump(exclude_none=True)
            if patch:
                company.update({k: str(v).strip() for k, v in patch.items()})
                updated["company"] = company
                changes.append("Company details updated")

        elif kind == "add_item" and op.item and (op.item.description or "").strip():
            new_item = {
                "id": f"li_ai_{len(items) + 1}",
                "description": op.item.description.strip(),
                "quantity": float(op.item.quantity if op.item.quantity is not None else 1),
                "unitPrice": float(op.item.unitPrice if op.item.unitPrice is not None else 0),
                "discountPct": float(op.item.discountPct if op.item.discountPct is not None else 0),
                "taxPct": float(op.item.taxPct if op.item.taxPct is not None else 0),
            }
            if op.item.priceSource:
                new_item["priceSource"] = op.item.priceSource
            items.append(new_item)
            changes.append(f"Added line item #{len(items)}")

        elif kind == "update_item" and op.lineNumber and op.item:
            idx = op.lineNumber - 1
            if 0 <= idx < len(items):
                target = dict(items[idx])
                patch = op.item.model_dump(exclude_none=True)
                for k, v in patch.items():
                    target[k] = v.strip() if isinstance(v, str) else v
                items[idx] = target
                changes.append(f"Updated line item #{op.lineNumber}")

        elif kind == "remove_item" and op.lineNumber:
            idx = op.lineNumber - 1
            if len(items) > 1 and 0 <= idx < len(items):
                items.pop(idx)
                changes.append(f"Removed line item #{op.lineNumber}")

        elif kind == "set_all_discounts":
            pct = _to_decimal_str(op.value)
            if 0 <= pct <= 100:
                for it in items:
                    it["discountPct"] = pct
                changes.append(f"Set {pct:g}% discount on all items")

        elif kind == "set_all_tax":
            pct = _to_decimal_str(op.value)
            if 0 <= pct <= 100:
                for it in items:
                    it["taxPct"] = pct
                changes.append(f"Set {pct:g}% tax on all items")

    updated["items"] = items
    return updated, changes
