import uuid

from django.core.files.storage import default_storage
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods

from .models import Quotation

MAX_SIZE = 2 * 1024 * 1024  # 2 MB


def image_type(header):
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if header.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if header.startswith((b"GIF87a", b"GIF89a")):
        return "gif"
    return None


@csrf_protect
@require_http_methods(["POST"])
def upload_file(request, quotation_id):
    kind = request.POST.get("kind")
    file = request.FILES.get("file")
    if kind not in ("logo", "signature") or not file:
        return JsonResponse({"detail": "Choose a logo or signature file."}, status=400)
    if file.size > MAX_SIZE:
        return JsonResponse({"detail": "File must be under 2 MB."}, status=400)

    ext = image_type(file.read(8))
    file.seek(0)
    if not ext:
        return JsonResponse({"detail": "Only PNG, JPG or GIF allowed."}, status=400)

    path = default_storage.save(f"{kind}s/{uuid.uuid4().hex}.{ext}", file)
    url = default_storage.url(path)

    # Link it to the quotation only if Django has that quotation
    q = Quotation.objects.filter(pk=quotation_id).first()
    if q:
        q.company = {**(q.company or {}), kind: url}
        q.save(update_fields=["company", "updated_at"])
    return JsonResponse({"url": url}, status=201)