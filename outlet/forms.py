from django import forms
from .models import Sale, Payment, Expense, Product, StockMovement, Customer, Setting

def date_input():
    # Browsers only show a saved date when it is written as 2026-12-20.
    return forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


def positive(amount):
    if amount is not None and amount <= 0:
        raise forms.ValidationError("Amount 0 se zyada hona chahiye.")
    return amount


class SaleForm(forms.ModelForm):
    """Case entry: EVERY column optional.

    A completely blank full-cash sale (sirf type = Cash sale) and a
    price/advance-only instalment entry both save. Details baad mein
    Edit se bharein ya dobara blank kar dein.
    """
    class Meta:
        model = Sale
        fields = ["sale_type", "customer", "customer_name", "contact_number",
                  "id_card_number", "address", "product", "item_description",
                  "item_model", "no_of_items",
                  "date", "cost_price", "total_price", "down_payment",
                  "instalments_total", "instalment_amount", "surcharge",
                  "remarks"]
        labels = {"sale_type": "Sale type", "customer_name": "Name", "address": "Address",
                  "contact_number": "Contact Number",
                  "id_card_number": "ID Card Number",
                  "item_description": "Purchased Item Description",
                  "no_of_items": "No. of Items", "item_model": "Model",
                  "date": "Date of Purchase", "cost_price": "Item cost",
                  "total_price": "Item price (Rs.)",
                  "down_payment": "Advance / down payment",
                  "instalments_total": "Total instalments",
                  "instalment_amount": "Item Instalment Amount",
                  "surcharge": "Surcharge", "remarks": "Remarks",
                  "customer": "Existing customer (optional)",
                  "product": "Existing product (optional)"}
        widgets = {"date": date_input(),
                   "remarks": forms.Textarea(attrs={"rows": 2})}
        help_texts = {
            "sale_type": "Sab columns optional hain. Blank naam = 'Bina naam case'.",
            "down_payment": "Cash sale par blank/0 rakhein (poori rakam cash mein count hoti hai).",
            "instalments_total": "Profit hamesha 12 par divide hota hai.",
            "instalment_amount": "Blank rakhein to auto: (price - advance) / total instalments.",
            "surcharge": "Late-charge collection se remaining surcharge kam hota jayega."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.required = False

    def clean(self):
        data = super().clean()
        for name in ("cost_price", "total_price", "down_payment", "instalment_amount", "surcharge"):
            if (data.get(name) or 0) < 0:
                self.add_error(name, "Minus amount nahi ho sakta.")
        return data

    def clean_sale_type(self):
        return self.cleaned_data.get("sale_type") or Sale.INSTALMENT

class PaymentForm(forms.ModelForm):
    class Meta:
        model = Payment
        fields = ["sale", "date", "kind", "amount", "note"]
        labels = {"sale": "Case", "kind": "Type", "amount": "Amount (Rs)"}
        widgets = {"date": date_input()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["sale"].queryset = Sale.objects.select_related(
            "customer", "product").prefetch_related("payments").order_by("-id")
        self.fields["sale"].label_from_instance = lambda s: " - ".join(
            x for x in (s.display_name, s.display_item, f"baqaya Rs {s.total_outstanding:,.0f}"
                        if s.sale_type != Sale.CASH else "cash sale") if x)

    def clean_amount(self): return positive(self.cleaned_data["amount"])

class ExpenseForm(forms.ModelForm):
    class Meta:
        model = Expense
        fields = ["date", "kind", "title", "amount", "paid_from"]
        labels = {"kind": "Type", "title": "Tafseel", "amount": "Amount (Rs)"}
        widgets = {"date": date_input()}

    def clean_amount(self): return positive(self.cleaned_data["amount"])

class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = ["name", "sku", "cost_price", "sale_price", "stock_qty"]
        labels = {"sku": "SKU", "cost_price": "Cost price (Rs)",
                  "sale_price": "Sale price (Rs)", "stock_qty": "Stock quantity"}

class StockMovementForm(forms.ModelForm):
    class Meta:
        model = StockMovement
        fields = ["product", "date", "qty_change", "note"]
        labels = {"qty_change": "Quantity (+ / -)"}
        widgets = {"date": date_input()}

    def clean_qty_change(self):
        if not self.cleaned_data["qty_change"]:
            raise forms.ValidationError("0 se stock nahi badalta: + ya - quantity likhein.")
        return self.cleaned_data["qty_change"]

class CustomerForm(forms.ModelForm):
    class Meta:
        model = Customer
        fields = ["name", "phone", "address", "id_card_number"]
        labels = {"phone": "Contact Number", "id_card_number": "ID Card Number"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.required = False

class SettingForm(forms.ModelForm):
    class Meta:
        model = Setting
        fields = ["opening_cash", "opening_bank", "monthly_advance"]
        labels = {"opening_cash": "Opening cash (Rs)", "opening_bank": "Opening bank (Rs)",
                  "monthly_advance": "Monthly advance (Rs)"}



class PurchaseForm(forms.Form):
    # Purchasing: dealer price + transportation-in/labor = item cost.
    date = forms.DateField(widget=date_input())
    dealer_name = forms.CharField(label="Dealer name")
    product = forms.ModelChoiceField(queryset=Product.objects.all(), required=False, label="Existing inventory item (optional)")
    new_product_name = forms.CharField(required=False, label="Ya naya item name (agar existing item select nahi kiya)")
    quantity = forms.IntegerField(min_value=1, initial=1, label="Quantity")
    dealer_price = forms.DecimalField(min_value=0, label="Dealer price per item (Rs)")
    transport_labor = forms.DecimalField(min_value=0, initial=0, label="Transportation-in / labor - total (Rs)", help_text="Item cost = (dealer price x quantity) + transportation-in/labor. Ye cost inventory item par lagti hai.")
    sale_price = forms.DecimalField(min_value=0, required=False, label="Sale price per item (Rs, optional)")
    paid_amount = forms.DecimalField(min_value=0, initial=0, label="Paid amount - abhi dealer ko diya (Rs)", help_text="Ye amount cash/bank balance se minus hoga. Baqi amount dealer payable (udhaar) rahega.")
    paid_from = forms.ChoiceField(choices=[("cash", "Cash"), ("bank", "Bank")], label="Paid from")
    note = forms.CharField(required=False, label="Note")

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get("product") and not (cleaned.get("new_product_name") or "").strip():
            raise forms.ValidationError("Existing inventory item select karein ya naya item name likhein.")
        total_cost = (cleaned.get("dealer_price") or 0) * (cleaned.get("quantity") or 0) + (cleaned.get("transport_labor") or 0)
        if (cleaned.get("paid_amount") or 0) > total_cost:
            raise forms.ValidationError("Paid amount total item cost se zyada nahi ho sakta.")
        return cleaned


class DealerPaymentForm(forms.Form):
    """Udhaar ki wapsi: adds to what was already paid on one purchase."""
    amount = forms.DecimalField(min_value=1, max_digits=14, decimal_places=2, label="Amount (Rs)")

    def __init__(self, *args, purchase, **kwargs):
        self.purchase = purchase
        super().__init__(*args, **kwargs)

    def clean_amount(self):
        if self.cleaned_data["amount"] > self.purchase.payable_amount:
            raise forms.ValidationError(
                f"Is purchase par sirf Rs {self.purchase.payable_amount:,.0f} baqi hain.")
        return self.cleaned_data["amount"]
