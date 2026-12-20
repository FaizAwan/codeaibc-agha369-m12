from django.contrib import admin

from .models import Customer, Expense, Payment, Product, Purchase, Sale, Setting, StockMovement

admin.site.site_header = "Mr. Twelve admin"
admin.site.site_title = "Mr. Twelve"
admin.site.index_title = "Records aur users"
admin.site.empty_value_display = "—"


def money(name, label, sort=True):
    """A 'Rs 12,000' column. sort=False for figures worked out in Python (not database columns)."""
    def show(obj):
        v = getattr(obj, name)
        return "—" if v is None else f"Rs\u00a0{v:,.0f}"
    show.__name__ = f"{name}_rs"
    show.short_description = label
    if sort: show.admin_order_field = name
    return show


class PaymentInline(admin.TabularInline):
    model = Payment
    extra = 0


@admin.register(Sale)
class SaleAdmin(admin.ModelAdmin):
    list_display = ["customer_label", "item_label", "sale_type", "date", money("total_price", "Price"), "outstanding"]
    list_filter = ["sale_type", "date"]
    search_fields = ["customer_name", "contact_number", "id_card_number", "item_description", "item_model", "customer__name"]
    date_hierarchy = "date"
    autocomplete_fields = ["customer", "product"]
    inlines = [PaymentInline]
    list_per_page = 50
    fieldsets = [("Customer", {"fields": ["customer", "customer_name", "contact_number", "id_card_number", "address"]}),
                 ("Item", {"fields": ["product", "item_description", "item_model", "no_of_items", "date", "sale_type"]}),
                 ("Hisaab", {"fields": ["cost_price", "total_price", "down_payment", "instalments_total", "instalment_amount", "surcharge"]}),
                 ("Remarks", {"fields": ["remarks", "note"]})]

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("customer", "product").prefetch_related("payments")

    @admin.display(description="Customer", ordering="customer_name")
    def customer_label(self, obj): return obj.display_name

    @admin.display(description="Item", ordering="item_description")
    def item_label(self, obj): return obj.display_item or "—"

    @admin.display(description="Outstanding")
    def outstanding(self, obj):
        return "—" if obj.sale_type == Sale.CASH else f"Rs\u00a0{obj.total_outstanding:,.0f}"


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ["sale", "date", "kind", money("amount", "Amount"), "note"]
    list_filter = ["kind", "date"]
    search_fields = ["sale__customer_name", "sale__customer__name", "note"]
    date_hierarchy = "date"
    autocomplete_fields = ["sale"]
    list_select_related = ["sale__customer"]


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ["__str__", "phone", "id_card_number", "address"]
    search_fields = ["name", "phone", "id_card_number", "address"]


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ["name", "sku", "stock_qty", money("cost_price", "Cost"), money("sale_price", "Sale price")]
    search_fields = ["name", "sku"]

    def has_delete_permission(self, request, obj=None):
        # Deleting a product would take its purchases (and the dealer udhaar) with it.
        if obj and (obj.purchases.exists() or obj.movements.exists()): return False
        return super().has_delete_permission(request, obj)

    def get_actions(self, request):
        actions = super().get_actions(request)
        actions.pop("delete_selected", None)
        return actions


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = ["title", "date", "kind", money("amount", "Amount"), "paid_from"]
    list_filter = ["kind", "paid_from", "date"]
    search_fields = ["title"]
    date_hierarchy = "date"


class LookOnly(admin.ModelAdmin):
    """These change stock and average cost together, so they are entered in the shop pages only."""
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False


@admin.register(Purchase)
class PurchaseAdmin(LookOnly):
    list_display = ["dealer_name", "product", "date", "quantity", money("total_cost", "Total cost", False),
                    money("payable_amount", "Payable", False)]
    list_filter = ["paid_from", "date"]
    search_fields = ["dealer_name", "product__name"]


@admin.register(StockMovement)
class StockMovementAdmin(LookOnly):
    list_display = ["product", "date", "qty_change", "note"]
    list_filter = ["date"]
    search_fields = ["product__name", "note"]


@admin.register(Setting)
class SettingAdmin(admin.ModelAdmin):
    list_display = ["__str__", money("opening_cash", "Opening cash"), money("opening_bank", "Opening bank"),
                    money("monthly_advance", "Monthly advance")]

    def has_add_permission(self, request): return not Setting.objects.exists()
    def has_delete_permission(self, request, obj=None): return False
