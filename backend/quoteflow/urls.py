from django.contrib import admin
from django.urls import path, re_path
from quotations import views, api
from quotations.uploads import upload_file

urlpatterns = [
    path("admin/", admin.site.urls),

    # JSON API — quotation CRUD and submission
    path("api/quotations/", api.quotation_collection, name="quotation_collection"),
    path("api/quotations/<str:quotation_id>/", api.quotation_detail, name="quotation_detail"),
    path("api/quotations/<str:quotation_id>/submit/", api.submit_quotation, name="submit_quotation"),
    path("api/quotations/<str:quotation_id>/files/", upload_file),

    # Existing frontend screens served by Django templates
    path("", views.page, {"template_name": "dashboard.html"}, name="dashboard"),
    path("dashboard/", views.page, {"template_name": "dashboard.html"}),
    path("home/", views.page, {"template_name": "public/home.html"}),
    path("about/", views.page, {"template_name": "public/about.html"}),
    path("contact/", views.page, {"template_name": "public/contact.html"}),
    path("login/", views.page, {"template_name": "login.html"}),
    path("register/", views.page, {"template_name": "register.html"}),
    path("quotations/", views.page, {"template_name": "quotations/quotation_list.html"}),
    path("quotations/create/", views.page, {"template_name": "quotations/quotation_form.html"}),
    path("quotations/templates/", views.page, {"template_name": "quotations/template_selection.html"}),
    path("quotations/branding/", views.page, {"template_name": "quotations/upload_branding.html"}),
    path("quotations/preview/", views.page, {"template_name": "quotations/quotation_preview.html"}),
    path("quotations/edit/", views.page, {"template_name": "quotations/quotation_edit.html"}),
    path("clients/", views.page, {"template_name": "clients.html"}),
    path("company-profile/", views.page, {"template_name": "company_profile.html"}),
    path("settings/", views.page, {"template_name": "settings.html"}),
]
from django.conf import settings
from django.conf.urls.static import static
urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)