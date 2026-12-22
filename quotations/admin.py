from django.contrib import admin
from .models import Quotation
@admin.register(Quotation)
class QuotationAdmin(admin.ModelAdmin):
    list_display = ("number", "status", "currency", "grand_total", "updated_at")
    list_filter = ("status", "currency")
    search_fields = ("number", "client")
