from django.shortcuts import redirect, render
from django.views.decorators.csrf import ensure_csrf_cookie

PUBLIC_TEMPLATES = {
    "public/home.html",
    "public/about.html",
    "public/contact.html",
    "login.html",
    "register.html",
}


@ensure_csrf_cookie
def page(request, template_name):
    if template_name not in PUBLIC_TEMPLATES and not request.user.is_authenticated:
        return redirect("/login/")
    if template_name in ("login.html", "register.html") and request.user.is_authenticated:
        return redirect("/")
    return render(request, template_name)
