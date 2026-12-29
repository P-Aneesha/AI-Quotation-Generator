from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path, include

from quotations import api, views
from quotations.uploads import upload_file

urlpatterns = [
    path("admin/", admin.site.urls),

    # Authentication API
    path("api/auth/register/", api.auth_register, name="auth_register"),
    path("api/auth/login/", api.auth_login, name="auth_login"),
    path("api/auth/logout/", api.auth_logout, name="auth_logout"),
    path("api/auth/me/", api.auth_me, name="auth_me"),

    # Workspace bootstrap, company profile, clients, terms, notifications, templates
    path("api/workspace/", api.workspace_bootstrap, name="workspace_bootstrap"),
    path("api/templates/", api.templates_list, name="templates_list"),
    path("api/company-profile/", api.company_profile_view, name="company_profile"),
    path("api/clients/", api.client_collection, name="client_collection"),
    path("api/clients/<int:client_id>/", api.client_detail, name="client_detail"),
    path("api/terms/", api.terms_collection, name="terms_collection"),
    path("api/terms/<int:term_id>/", api.terms_detail, name="terms_detail"),
    path("api/notifications/", api.notifications_list, name="notifications_list"),
    path("api/notifications/read-all/", api.notifications_read_all, name="notifications_read_all"),

    # Real Groq AI API
    path("api/ai/status/", api.ai_status_view, name="ai_status"),
    path("api/ai/chat/", api.global_ai_chat, name="global_ai_chat"),
    path("api/ai/generate-quotation/", api.ai_generate_quotation, name="ai_generate_quotation"),

    # Quotation CRUD, workflow, history, files, export & AI chat
    path("api/quotations/", api.quotation_collection, name="quotation_collection"),
    path("api/quotations/<str:quotation_id>/", api.quotation_detail, name="quotation_detail"),
    path("api/quotations/<str:quotation_id>/submit/", api.submit_quotation, name="submit_quotation"),
    path("api/quotations/<str:quotation_id>/status/", api.set_quotation_status, name="set_quotation_status"),
    path("api/quotations/<str:quotation_id>/duplicate/", api.duplicate_quotation, name="duplicate_quotation"),
    path("api/quotations/<str:quotation_id>/history/", api.quotation_history, name="quotation_history"),
    path("api/quotations/<str:quotation_id>/chat/", api.quotation_chat, name="quotation_chat"),
    path("api/quotations/<str:quotation_id>/files/", upload_file, name="quotation_upload_file"),
    path("api/quotations/<str:quotation_id>/export/", api.quotation_export_pdf, name="quotation_export_pdf"),

    # Frontend pages served by Django templates (from ../frontend/templates/)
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

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
