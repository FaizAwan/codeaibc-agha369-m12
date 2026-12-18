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
