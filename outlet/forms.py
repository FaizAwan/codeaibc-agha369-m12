from django import forms
from .models import Sale, Payment, Expense, Product, StockMovement, Customer, Setting

class SaleForm(forms.ModelForm):
    class Meta:
        model = Sale
        fields = ["sale_type", "payment_method", "credit_name", "credit_care_of", "credit_handed_to", "customer_name", "address", "contact_number", "id_card_number", "item_description", "no_of_items", "quantity", "item_model", "date", "cost_price", "total_price", "down_payment", "instalments_total", "instalment_amount", "surcharge", "remarks", "customer", "product"]
        labels = {"sale_type": "Sale type (Cash / Instalment / Credit)", "payment_method": "Raqam kis mein aayi? Cash / Online-bank", "credit_name": "Credit: kis ke naam par hai", "credit_care_of": "Credit: kis ke care-of (c/o) gayi", "credit_handed_to": "Credit: handover kis ko hui", "customer_name": "Name", "address": "Address", "contact_number": "Contact Number", "id_card_number": "ID Card Number", "item_description": "Purchased Item Description", "no_of_items": "No. of Items", "quantity": "Quantity (stock se kitni gayi)", "item_model": "Model", "date": "Date of Purchase", "cost_price": "Item cost", "total_price": "Item price (Rs.)", "down_payment": "Advance / down payment", "instalments_total": "Total instalments", "instalment_amount": "Item Instalment Amount", "surcharge": "Surcharge", "remarks": "Remarks", "customer": "Existing customer (optional)", "product": "Existing product (optional, stock se kam hoga)"}
        widgets = {"date": forms.DateInput(attrs={"type": "date"}), "remarks": forms.Textarea(attrs={"rows": 2})}
        help_texts = {"sale_type": "Cash select karein to instalment options band ho jayenge. Credit par naam/care-of/handover likhein.", "payment_method": "Cash sale ya advance/down payment cash mein aaya ya online/bank mein, select karein.", "down_payment": "Cash sale par blank/0 rakhein (poori rakam payment method mein count hoti hai).", "instalments_total": "Profit hamesha 12 par divide hota hai.", "instalment_amount": "Blank rakhein to auto: (price - advance) / total instalments."}
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.required = False
        self.fields["payment_method"].initial = "cash"
        self.fields["quantity"].initial = 1
    def clean_sale_type(self):
        return self.cleaned_data.get("sale_type") or Sale.INSTALMENT
    def clean(self):
        cleaned = super().clean()
        sale_type = cleaned.get("sale_type") or Sale.INSTALMENT
        if not cleaned.get("payment_method"):
            cleaned["payment_method"] = "cash"
        qty = cleaned.get("no_of_items") or cleaned.get("quantity") or 1
        cleaned["quantity"] = qty
        if not cleaned.get("no_of_items"):
            cleaned["no_of_items"] = qty
        if sale_type == Sale.CASH:
            cleaned["down_payment"] = 0; cleaned["instalments_total"] = 0; cleaned["instalment_amount"] = 0
            cleaned["credit_name"] = ""; cleaned["credit_care_of"] = ""; cleaned["credit_handed_to"] = ""
        elif sale_type == "credit":
            cleaned["instalments_total"] = 0; cleaned["instalment_amount"] = 0
            if not (cleaned.get("credit_name") or "").strip():
                self.add_error("credit_name", "Credit sale par likhein cheez kis ke naam par hai.")
        elif sale_type == Sale.INSTALMENT:
            cleaned["credit_name"] = ""; cleaned["credit_care_of"] = ""; cleaned["credit_handed_to"] = ""
        return cleaned

class PaymentForm(forms.ModelForm):
    class Meta:
        model = Payment
        fields = ["sale", "date", "kind", "amount", "note"]
        labels = {"kind": "Payment kis mein aayi? Cash / Online-bank / Recovery / Late charges"}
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
    date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    dealer_name = forms.CharField(label="Dealer name")
    product = forms.ModelChoiceField(queryset=Product.objects.all(), required=False, label="Existing inventory item (optional)")
    new_product_name = forms.CharField(required=False, label="Ya naya item name")
    quantity = forms.IntegerField(min_value=1, initial=1, label="Quantity")
    dealer_price = forms.DecimalField(min_value=0, label="Dealer price per item (Rs)")
    transport_labor = forms.DecimalField(min_value=0, initial=0, label="Transportation-in / labor total (Rs)")
    sale_price = forms.DecimalField(min_value=0, required=False, label="Sale price per item (Rs, optional)")
    paid_amount = forms.DecimalField(min_value=0, initial=0, label="Paid amount dealer ko diya (Rs)")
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
