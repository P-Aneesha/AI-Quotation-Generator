from django.db import migrations, models

class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [
        migrations.CreateModel(
            name="Quotation",
            fields=[
                ("id", models.CharField(max_length=80, primary_key=True, serialize=False)),
                ("number", models.CharField(max_length=80, unique=True)),
                ("status", models.CharField(choices=[("DRAFT", "Draft"), ("SENT", "Sent"), ("ACCEPTED", "Accepted"), ("REJECTED", "Rejected")], default="DRAFT", max_length=12)),
                ("issue_date", models.DateField(blank=True, null=True)),
                ("valid_until", models.DateField(blank=True, null=True)),
                ("currency", models.CharField(default="USD", max_length=3)),
                ("reference", models.CharField(blank=True, default="", max_length=160)),
                ("company", models.JSONField(blank=True, default=dict)),
                ("client", models.JSONField(blank=True, default=dict)),
                ("items", models.JSONField(default=list)),
                ("payment_terms", models.TextField(blank=True, default="")),
                ("delivery_timeline", models.TextField(blank=True, default="")),
                ("notes", models.TextField(blank=True, default="")),
                ("terms", models.TextField(blank=True, default="")),
                ("subtotal", models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ("discount_total", models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ("taxable_total", models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ("tax_total", models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ("grand_total", models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ["-updated_at"]},
        )
    ]
