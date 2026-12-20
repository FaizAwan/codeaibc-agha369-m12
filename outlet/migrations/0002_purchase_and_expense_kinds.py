import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models


def create_purchase(apps, schema_editor):
    """The live database already has this table (older code built it by hand): keep it."""
    Purchase = apps.get_model("outlet", "Purchase")
    with schema_editor.connection.cursor() as c:
        tables = schema_editor.connection.introspection.table_names(c)
    if Purchase._meta.db_table not in tables:
        schema_editor.create_model(Purchase)


class Migration(migrations.Migration):
    dependencies = [("outlet", "0001_initial")]
    operations = [
        migrations.SeparateDatabaseAndState(state_operations=[
            migrations.CreateModel(
                name="Purchase",
                fields=[
                    ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                    ("date", models.DateField(default=django.utils.timezone.localdate)),
                    ("dealer_name", models.CharField(max_length=200)),
                    ("quantity", models.PositiveIntegerField(default=1)),
                    ("dealer_price", models.DecimalField(decimal_places=2, help_text="Dealer price per item (Rs)", max_digits=14)),
                    ("transport_labor", models.DecimalField(decimal_places=2, default=0, help_text="Transportation-in / labor, total for this purchase (Rs)", max_digits=14)),
                    ("paid_amount", models.DecimalField(decimal_places=2, default=0, help_text="Abhi dealer ko diya gaya amount (Rs)", max_digits=14)),
                    ("paid_from", models.CharField(choices=[("cash", "Cash"), ("bank", "Bank")], default="cash", max_length=10)),
                    ("note", models.CharField(blank=True, max_length=300)),
                    ("product", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="purchases", to="outlet.product")),
                ],
            ),
        ]),
        migrations.RunPython(create_purchase, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="expense", name="kind",
            field=models.CharField(choices=[("salary", "Salary"), ("rent", "Shop rent"), ("maintenance", "Maintenance"), ("utilities", "Utilities"), ("other", "Other expense")], default="other", max_length=20)),
    ]
