from django.conf import settings
from django.db import models


class CompanyProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="company_profile",
    )
    name = models.CharField(max_length=255, blank=True, default="")
    address = models.TextField(blank=True, default="")
    email = models.EmailField(max_length=254, blank=True, default="")
    phone = models.CharField(max_length=30, blank=True, default="")
    tax_id = models.CharField(max_length=100, blank=True, default="")
    website = models.CharField(max_length=255, blank=True, default="")
    user_role = models.CharField(max_length=120, blank=True, default="Workspace Owner")
    logo = models.ImageField(upload_to="logos/", max_length=100, null=True, blank=True)
    signature = models.ImageField(upload_to="signatures/", max_length=100, null=True, blank=True)
    default_currency = models.CharField(max_length=3, default="USD")
    default_tax_pct = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    default_validity_days = models.PositiveIntegerField(default=30)
    default_payment_terms = models.TextField(blank=True, default="")
    default_delivery_timeline = models.TextField(blank=True, default="")
    default_notes = models.TextField(blank=True, default="")
    default_terms = models.TextField(blank=True, default="")
    number_prefix = models.CharField(max_length=40, default="QT-2026-")
    next_number_seq = models.PositiveIntegerField(default=1001)
    auto_save_drafts = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "company_profiles"

    def __str__(self):
        return self.name or f"CompanyProfile({self.user_id})"


class Client(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="clients",
    )
    name = models.CharField(max_length=255)
    contact_person = models.CharField(max_length=160, blank=True, default="")
    email = models.EmailField(max_length=254, blank=True, default="")
    phone = models.CharField(max_length=40, blank=True, default="")
    address = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "clients"
        ordering = ["-updated_at"]

    def __str__(self):
        return self.name


class Quotation(models.Model):
    STATUS_CHOICES = [
        ("DRAFT", "Draft"),
        ("SENT", "Sent"),
        ("ACCEPTED", "Accepted"),
        ("REJECTED", "Rejected"),
    ]
    TEMPLATE_CHOICES = [
        ("classic", "Classic"),
        ("modern", "Modern"),
        ("minimal", "Minimal"),
        ("bold", "Bold"),
        ("corporate", "Corporate"),
        ("creative", "Creative"),
    ]

    id = models.CharField(primary_key=True, max_length=80)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="quotations",
        null=True,
        blank=True,
    )
    number = models.CharField(max_length=80, unique=True)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default="DRAFT")
    template_id = models.CharField(max_length=32, choices=TEMPLATE_CHOICES, default="modern")
    issue_date = models.DateField(null=True, blank=True)
    valid_until = models.DateField(null=True, blank=True)
    currency = models.CharField(max_length=3, default="USD")
    reference = models.CharField(max_length=160, blank=True, default="")
    company = models.JSONField(default=dict, blank=True)
    client = models.JSONField(default=dict, blank=True)
    items = models.JSONField(default=list)
    payment_terms = models.TextField(blank=True, default="")
    delivery_timeline = models.TextField(blank=True, default="")
    notes = models.TextField(blank=True, default="")
    terms = models.TextField(blank=True, default="")
    logo_url = models.CharField(max_length=500, blank=True, default="")
    signature_url = models.CharField(max_length=500, blank=True, default="")
    subtotal = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    discount_total = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    taxable_total = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    tax_total = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    grand_total = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self):
        return self.number


class LineItem(models.Model):
    quotation = models.ForeignKey(
        Quotation,
        on_delete=models.CASCADE,
        related_name="line_items",
    )
    sort_order = models.PositiveIntegerField(default=0)
    description = models.TextField()
    quantity = models.DecimalField(max_digits=12, decimal_places=2, default=1)
    unit_price = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    discount_pct = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    tax_pct = models.DecimalField(max_digits=5, decimal_places=2, default=0)

    class Meta:
        db_table = "quotation_line_items"
        ordering = ["sort_order", "id"]

    def __str__(self):
        return f"{self.quotation_id} #{self.sort_order + 1}: {self.description[:40]}"


class ChatMessage(models.Model):
    ROLE_CHOICES = [
        ("user", "User"),
        ("assistant", "Assistant"),
    ]

    quotation = models.ForeignKey(
        Quotation,
        on_delete=models.CASCADE,
        related_name="chat_messages",
        null=True,
        blank=True,
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="chat_messages",
        null=True,
        blank=True,
    )
    role = models.CharField(max_length=10, choices=ROLE_CHOICES)
    content = models.TextField()
    badge = models.CharField(max_length=160, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "quotation_chat_messages"
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"{self.role} ({self.quotation_id or 'global'}): {self.content[:40]}"


class QuotationRevision(models.Model):
    quotation = models.ForeignKey(
        Quotation,
        on_delete=models.CASCADE,
        related_name="revisions",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="quotation_revisions",
    )
    source = models.CharField(max_length=20, default="ui")
    summary = models.CharField(max_length=255, blank=True, default="")
    snapshot = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "quotation_revisions"
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.quotation_id} [{self.source}] @ {self.created_at}"


class TermsSnippet(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="terms_snippets",
    )
    name = models.CharField(max_length=160)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "terms_snippets"
        ordering = ["name", "id"]

    def __str__(self):
        return self.name


class Notification(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    title = models.CharField(max_length=160)
    message = models.TextField(blank=True, default="")
    icon = models.CharField(max_length=60, default="bi-info-circle-fill")
    color = models.CharField(max_length=24, default="#4f46e5")
    unread = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "notifications"
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return self.title
