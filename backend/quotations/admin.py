from django.contrib import admin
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


@admin.register(CompanyProfile)
class CompanyProfileAdmin(admin.ModelAdmin):
    list_display = ("name", "user", "default_currency", "email", "updated_at")
    search_fields = ("name", "email", "user__email", "user__username")


@admin.register(Client)
class ClientAdmin(admin.ModelAdmin):
    list_display = ("name", "contact_person", "email", "owner", "updated_at")
    search_fields = ("name", "contact_person", "email")


class LineItemInline(admin.TabularInline):
    model = LineItem
    extra = 0


@admin.register(Quotation)
class QuotationAdmin(admin.ModelAdmin):
    list_display = ("number", "owner", "status", "template_id", "currency", "grand_total", "updated_at")
    list_filter = ("status", "currency", "template_id")
    search_fields = ("number", "reference")
    inlines = [LineItemInline]


@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ("role", "quotation", "owner", "badge", "created_at")
    list_filter = ("role",)


@admin.register(QuotationRevision)
class QuotationRevisionAdmin(admin.ModelAdmin):
    list_display = ("quotation", "source", "actor", "summary", "created_at")
    list_filter = ("source",)


@admin.register(TermsSnippet)
class TermsSnippetAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "updated_at")


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("title", "owner", "unread", "created_at")
    list_filter = ("unread",)
