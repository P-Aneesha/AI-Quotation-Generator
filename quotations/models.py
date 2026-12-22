from django.db import models

class Quotation(models.Model):
    STATUS_CHOICES = [
        ("DRAFT", "Draft"),
        ("SENT", "Sent"),
        ("ACCEPTED", "Accepted"),
        ("REJECTED", "Rejected"),
    ]
    id = models.CharField(primary_key=True, max_length=80)
    number = models.CharField(max_length=80, unique=True)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default="DRAFT")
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
