from django import forms
from .models import Sale, Payment, Expense, Product, StockMovement, Customer, Setting

class SaleForm(forms.ModelForm):
    """Case entry: EVERY column optional.

    A completely blank full-cash sale (sirf type = Cash sale) and a
    price/advance-only instalment entry both save. Details baad mein
    Edit se bharein ya dobara blank kar dein.
    """
    class Meta:
        model = Sale
        fields = ["sale_type", "customer_name", "address", "contact_number",
                  "id_card_number", "item_description", "no_of_items", "item_model",
                  "date", "cost_price", "total_price", "down_payment",
                  "instalments_total", "instalment_amount", "surcharge",
                  "remarks", "customer", "product"]
        labels = {"customer_name": "Name", "address": "Address",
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
        widgets = {"date": forms.DateInput(attrs={"type": "date"}),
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

    def clean_sale_type(self):
        return self.cleaned_data.get("sale_type") or Sale.INSTALMENT

class PaymentForm(forms.ModelForm):
    class Meta:
        model = Payment
        fields = ["sale", "date", "kind", "amount", "note"]
        widgets = {"date": forms.DateInput(attrs={"type": "date"})}

class ExpenseForm(forms.ModelForm):
    class Meta:
        model = Expense
        fields = ["date", "kind", "title", "amount", "paid_from"]
        widgets = {"date": forms.DateInput(attrs={"type": "date"})}

class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = ["name", "sku", "cost_price", "sale_price", "stock_qty"]

class StockMovementForm(forms.ModelForm):
    class Meta:
        model = StockMovement
        fields = ["product", "date", "qty_change", "note"]
        widgets = {"date": forms.DateInput(attrs={"type": "date"})}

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



class PurchaseForm(forms.Form):
    # Purchasing: dealer price + transportation-in/labor = item cost.
    date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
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
