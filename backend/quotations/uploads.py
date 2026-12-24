import uuid

from django.core.files.storage import default_storage
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods

from .models import CompanyProfile, Quotation

MAX_SIZE = 2 * 1024 * 1024  # 2 MB


def image_type(header: bytes):
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if header.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if header.startswith((b"GIF87a", b"GIF89a")):
        return "gif"
    if len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return "webp"
    return None


@csrf_protect
@require_http_methods(["POST", "DELETE"])
def upload_file(request, quotation_id):
    if not request.user.is_authenticated:
        return JsonResponse({"detail": "Authentication required."}, status=401)

    q = Quotation.objects.filter(pk=quotation_id, owner=request.user).first()
    if not q:
        return JsonResponse({"detail": "Quotation not found."}, status=404)

    kind = (request.POST.get("kind") or request.POST.get("type") or request.GET.get("kind") or request.GET.get("type") or "").strip().lower()
    if kind not in ("logo", "signature"):
        return JsonResponse({"detail": "Specify kind as 'logo' or 'signature'."}, status=400)

    save_as_default = str(request.POST.get("saveAsDefault", "")).lower() in ("1", "true", "yes")

    if request.method == "DELETE":
        if kind == "logo":
            q.logo_url = ""
            q.company = {**(q.company or {}), "logo": "", "logoDataUrl": ""}
            q.save(update_fields=["logo_url", "company", "updated_at"])
        else:
            q.signature_url = ""
            q.company = {**(q.company or {}), "signature": "", "signatureDataUrl": ""}
            q.save(update_fields=["signature_url", "company", "updated_at"])
        if save_as_default:
            cp, _ = CompanyProfile.objects.get_or_create(user=request.user)
            setattr(cp, kind, None)
            cp.save(update_fields=[kind, "updated_at"])
        return JsonResponse({"url": "", "kind": kind})

    file = request.FILES.get("file")
    if not file:
        return JsonResponse({"detail": "Choose a logo or signature image file."}, status=400)
    if file.size > MAX_SIZE:
        return JsonResponse({"detail": "File must be under 2 MB."}, status=400)

    ext = image_type(file.read(16))
    file.seek(0)
    if not ext:
        return JsonResponse({"detail": "Only PNG, JPG, GIF, or WEBP images are allowed."}, status=400)

    path = default_storage.save(f"{kind}s/{uuid.uuid4().hex}.{ext}", file)
    url = default_storage.url(path)

    if kind == "logo":
        q.logo_url = url
        q.company = {**(q.company or {}), "logo": url, "logoDataUrl": url}
        q.save(update_fields=["logo_url", "company", "updated_at"])
    else:
        q.signature_url = url
        q.company = {**(q.company or {}), "signature": url, "signatureDataUrl": url}
        q.save(update_fields=["signature_url", "company", "updated_at"])

    if save_as_default:
        cp, _ = CompanyProfile.objects.get_or_create(user=request.user)
        setattr(cp, kind, path)
        cp.save(update_fields=[kind, "updated_at"])

    return JsonResponse(
        {
            "url": url,
            "kind": kind,
            "meta": {"name": file.name, "size": file.size, "type": file.content_type},
        },
        status=201,
    )
