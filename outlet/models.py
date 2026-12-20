from decimal import Decimal
from django.db import models
from django.utils import timezone

D = Decimal
ZERO = D(0)


def _money(value):
    """Blank money columns count as 0 in calculations (all case columns optional)."""
    return value if value is not None else ZERO


class Setting(models.Model):
    """Opening balances + monthly advance (Rs 60,000). One row only."""
    opening_cash = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    opening_bank = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    monthly_advance = models.DecimalField(max_digits=14, decimal_places=2, default=60000)
    def __str__(self): return "Settings"

class Product(models.Model):
    name = models.CharField(max_length=200)
    sku = models.CharField(max_length=60, blank=True)
    cost_price = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    sale_price = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    stock_qty = models.IntegerField(default=0)
    def __str__(self): return self.name
    @property
    def stock_value(self): return _money(self.cost_price) * (self.stock_qty or 0)

class StockMovement(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="movements")
    date = models.DateField(default=timezone.localdate)
    qty_change = models.IntegerField(help_text="+ stock in, - stock out")
    note = models.CharField(max_length=200, blank=True)
    def save(self, *a, **kw):
        new = self.pk is None
        super().save(*a, **kw)
        if new:
            self.product.stock_qty += self.qty_change
            self.product.save(update_fields=["stock_qty"])

class Customer(models.Model):
    # Name is optional too: a case can be saved first and filled in later.
    name = models.CharField(max_length=200, blank=True, default="")
    phone = models.CharField(max_length=40, blank=True)
    address = models.CharField(max_length=300, blank=True)
    id_card_number = models.CharField(max_length=40, blank=True)
    def __str__(self): return self.name or "Bina naam case"

class Sale(models.Model):
    """One sale / instalment case, with the full 18-column register.

    Register columns: Name / Address, Contact Number, ID Card Number,
    Purchased Item Description, No. of Items, Model, Date of Purchase,
    Item cost, Item price (Rs.), Profit, Item Instalment Amount,
    Total Instalments Paid, Total Amount Paid, Balance Instalments,
    Balance Amount, Surcharge, Total Outstanding, Remarks.

    EVERY case-entry column is optional: a completely blank full-cash sale
    and a price/advance-only instalment entry both save. Details can be
    filled in (or blanked again) later through Edit. Blank name displays
    as "Bina naam case"; other blank columns display as "—".
    """
    CASH, INSTALMENT, OLD,CREDIT = "cash", "instalment", "old_default","credit"
    TYPE = [(CASH, "Cash sale"), (INSTALMENT, "Instalment sale (new case)"),
            (OLD, "Old / default case (pre-Feb-2025)"),(CREDIT,"Credit sale (udhaar)")]
    # Optional links to existing customer/product records (demo data only).
    customer = models.ForeignKey(Customer, on_delete=models.SET_NULL,
                                 null=True, blank=True, related_name="sales")
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True, blank=True)
    # --- Register identity / item columns (all optional) ---
    customer_name = models.CharField("Name", max_length=200, blank=True, default="")
    address = models.CharField("Address", max_length=300, blank=True, default="")
    contact_number = models.CharField("Contact Number", max_length=40, blank=True, default="")
    id_card_number = models.CharField("ID Card Number", max_length=40, blank=True, default="")
    item_description = models.CharField("Purchased Item Description",
                                        max_length=300, blank=True, default="")
    no_of_items = models.PositiveIntegerField("No. of Items", null=True, blank=True)
    item_model = models.CharField("Model", max_length=120, blank=True, default="")
    date = models.DateField("Date of Purchase", null=True, blank=True,
                            default=timezone.localdate)
    sale_type = models.CharField(max_length=20, choices=TYPE, default=INSTALMENT, blank=True)
    payment_method=models.CharField("Raqam kis mein aayi? Cash / Online-bank",max_length=10,choices=[("cash","Cash"),("online","Online / Bank")],default="cash",blank=True)
    quantity=models.PositiveIntegerField("Quantity (stock se kitni gayi)",default=1)
    credit_name=models.CharField("Credit: kis ke naam par hai",max_length=200,blank=True,default="")
    credit_care_of=models.CharField("Credit: kis ke care-of (c/o) gayi",max_length=200,blank=True,default="")
    credit_handed_to=models.CharField("Credit: handover kis ko hui",max_length=200,blank=True,default="")
    stock_deducted=models.BooleanField(default=False,editable=False)
    # --- Register money columns (all optional; blank = 0 in maths) ---
    cost_price = models.DecimalField("Item cost", max_digits=14, decimal_places=2,
                                     null=True, blank=True)
    total_price = models.DecimalField("Item price (Rs.)", max_digits=14, decimal_places=2,
                                      null=True, blank=True)
    down_payment = models.DecimalField("Advance / down payment", max_digits=14,
                                       decimal_places=2, null=True, blank=True, default=0)
    instalments_total = models.PositiveIntegerField("Total instalments",
                                                    null=True, blank=True, default=12)
    instalment_amount = models.DecimalField(
        "Item Instalment Amount", max_digits=14, decimal_places=2, null=True, blank=True,
        help_text="Blank rakhein to auto: (price - advance) / total instalments.")
    surcharge = models.DecimalField("Surcharge", max_digits=14, decimal_places=2,
                                    null=True, blank=True, default=0)
    remarks = models.TextField("Remarks", blank=True, default="")
    note = models.CharField(max_length=200, blank=True)  # kept for compatibility

    def __str__(self):
        return f"{self.display_name} - {self.total_price if self.total_price is not None else '—'}"

    # --- Display helpers (fall back to linked customer/product if set) ---
    @property
    def display_name(self):
        if self.customer_name:
            return self.customer_name
        if self.customer_id and self.customer.name:
            return self.customer.name
        return "Bina naam case"

    @property
    def display_address(self):
        return self.address or (self.customer.address if self.customer_id else "")

    @property
    def name_address(self):
        addr = self.display_address
        return f"{self.display_name} / {addr}" if addr else self.display_name

    @property
    def display_contact(self):
        return self.contact_number or (self.customer.phone if self.customer_id else "")

    @property
    def display_id_card(self):
        return self.id_card_number or (self.customer.id_card_number if self.customer_id else "")

    @property
    def display_item(self):
        return self.item_description or (self.product.name if self.product_id else "")

    @property
    def display_remarks(self):
        return self.remarks or self.note

    # --- Computed register columns ---
    @property
    def price(self): return _money(self.total_price)
    @property
    def cost(self): return _money(self.cost_price)
    @property
    def advance(self): return _money(self.down_payment)

    @property
    def profit(self):
        """Profit = price - cost (auto)."""
        return self.price - self.cost

    @property
    def total_profit(self): return self.profit

    @property
    def profit_per_instalment(self):
        # Owner rule: profit always divided by 12, even if instalments are fewer.
        return self.total_profit / D(12)

    @property
    def instalment_amount_effective(self):
        """Entered amount, else auto (price - advance) / total instalments."""
        if self.instalment_amount is not None:
            return self.instalment_amount
        if self.instalments_total:
            return (self.price - self.advance) / D(self.instalments_total)
        return None

    @property
    def instalment_payments(self):
        return self.payments.exclude(kind=Payment.LATE)

    @property
    def paid(self):
        """Instalment money received (advance aur late charges ke baghair)."""
        return self.instalment_payments.aggregate(s=models.Sum("amount"))["s"] or ZERO

    @property
    def total_instalments_paid(self):
        return self.instalment_payments.count()

    @property
    def total_amount_paid(self):
        """Advance + instalment payments received."""
        return self.advance + self.paid

    @property
    def balance_instalments(self):
        if not self.instalments_total:
            return None
        return max(self.instalments_total - self.total_instalments_paid, 0)

    @property
    def balance_amount(self):
        return self.price - self.total_amount_paid

    @property
    def balance_due(self):
        return self.balance_amount

    @property
    def late_charges_paid(self):
        return self.payments.filter(kind=Payment.LATE).aggregate(
            s=models.Sum("amount"))["s"] or ZERO

    @property
    def surcharge_remaining(self):
        """Surcharge still to collect; late-charge collection reduces it."""
        return max(_money(self.surcharge) - self.late_charges_paid, ZERO)

    @property
    def total_outstanding(self):
        """Balance Amount + remaining Surcharge."""
        return self.balance_amount + self.surcharge_remaining

    def register_row(self):
        """The 18 register columns as display strings (blank = '—')."""
        def txt(v): return str(v) if v not in (None, "") else "—"
        def rs(v): return f"Rs {v:,.0f}" if v is not None else "—"
        profit = self.profit if (self.total_price is not None
                                  or self.cost_price is not None) else None
        return [
            self.name_address,                                  # 1 Name / Address
            txt(self.display_contact),                          # 2 Contact Number
            txt(self.display_id_card),                          # 3 ID Card Number
            txt(self.display_item),                             # 4 Purchased Item Description
            txt(self.no_of_items),                              # 5 No. of Items
            txt(self.item_model),                               # 6 Model
            txt(self.date.isoformat() if self.date else ""),    # 7 Date of Purchase
            rs(self.cost_price),                                # 8 Item cost
            rs(self.total_price),                               # 9 Item price (Rs.)
            rs(profit),                                         # 10 Profit
            rs(self.instalment_amount_effective),               # 11 Item Instalment Amount
            txt(self.total_instalments_paid),                   # 12 Total Instalments Paid
            rs(self.total_amount_paid),                         # 13 Total Amount Paid
            txt(self.balance_instalments),                      # 14 Balance Instalments
            rs(self.balance_amount),                            # 15 Balance Amount
            rs(self.surcharge_remaining),                       # 16 Surcharge (remaining)
            rs(self.total_outstanding),                         # 17 Total Outstanding
            txt(self.display_remarks),                          # 18 Remarks
          txt(self.sale_type),txt(self.payment_method),txt(self.credit_name),txt(self.credit_care_of),txt(self.credit_handed_to),
        ]


REGISTER_HEADS = ["Name / Address", "Contact Number", "ID Card Number",
                  "Purchased Item Description", "No. of Items", "Model",
                  "Date of Purchase", "Item cost", "Item price (Rs.)", "Profit",
                  "Item Instalment Amount", "Total Instalments Paid",
                  "Total Amount Paid", "Balance Instalments", "Balance Amount",
                  "Surcharge", "Total Outstanding", "Remarks",'Sale type','Payment','Credit naam','Credit care-of','Credit handover']
def save(self,*args,**kwargs):
  old=None
  if self.pk:
    old=Sale.objects.filter(pk=self.pk).first()
  if self.sale_type=='cash':
    self.down_payment=0;self.instalments_total=0;self.instalment_amount=0;self.credit_name='';self.credit_care_of='';self.credit_handed_to=''
  if self.sale_type=='credit':
    self.instalments_total=0;self.instalment_amount=0
  if self.sale_type=='instalment':
    self.credit_name='';self.credit_care_of='';self.credit_handed_to=''
  if not self.payment_method:
    self.payment_method='cash'
  qty=int(getattr(self,'no_of_items',0) or getattr(self,'quantity',0) or 1)
  self.quantity=qty
  models.Model.save(self,*args,**kwargs)
  if self.product_id and not self.stock_deducted:
    StockMovement.objects.create(product=self.product,date=self.date,qty_change=-qty,note='Sale #'+str(self.pk)+' '+str(self.sale_type))
    Sale.objects.filter(pk=self.pk).update(stock_deducted=True);self.stock_deducted=True
  elif old and old.stock_deducted and (old.product_id!=self.product_id or int(old.quantity or old.no_of_items or 1)!=qty):
    if old.product_id:
              StockMovement.objects.create(product_id=old.product_id,date=self.date,qty_change=int(old.quantity or old.no_of_items or 1),note='Sale edit reversal #'+str(self.pk))
    if self.product_id:
              StockMovement.objects.create(product=self.product,date=self.date,qty_change=-qty,note='Sale edit #'+str(self.pk)+' '+str(self.sale_type))

Sale.save=save
class Payment(models.Model):
    CASH, ONLINE, OLD_REC, LATE = "cash", "online", "old_recovery", "late_charge"
    KIND = [(CASH, "Instalment - cash"), (ONLINE, "Instalment - online/bank"),
            (OLD_REC, "Old default recovery"), (LATE, "Late payment charges")]
    sale = models.ForeignKey(Sale, on_delete=models.CASCADE, related_name="payments")
    date = models.DateField(default=timezone.localdate)
    kind = models.CharField(max_length=20, choices=KIND, default=CASH)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    note = models.CharField(max_length=200, blank=True)
    def __str__(self): return f"{self.sale.display_name} {self.kind} {self.amount}"
    @property
    def profit_portion(self):
        """Profit counted in the month this payment is received."""
        if self.kind == self.LATE:
            return self.amount  # late charges = full profit
        if self.sale.sale_type == Sale.OLD or self.kind == self.OLD_REC:
            return self.sale.profit_per_instalment
        return self.sale.profit_per_instalment
    @property
    def commission_rate(self):
        if self.kind == self.LATE: return D("0.50")
        if self.sale.sale_type == Sale.OLD or self.kind == self.OLD_REC: return D("0.25")
        return D("0.50")
    @property
    def commission_portion(self):
        return self.profit_portion * self.commission_rate

class Expense(models.Model):
    SALARY, RENT, MAINT, OTHER = "salary", "rent", "maintenance", "other"
    KIND = [(SALARY, "Salary"), (RENT, "Shop rent"),
            (MAINT, "Maintenance"), (OTHER, "Other expense")]
    date = models.DateField(default=timezone.localdate)
    kind = models.CharField(max_length=20, choices=KIND, default=OTHER)
    title = models.CharField(max_length=200)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    paid_from = models.CharField(max_length=10, choices=[("cash", "Cash"), ("bank", "Bank")], default="cash")
    def __str__(self): return f"{self.title} {self.amount}"



class Purchase(models.Model):
    # Dealer se khareed: (dealer price x quantity) + transportation-in/labor = total item cost.
    # Paid amount cash/bank balance se minus hota hai, baqi dealer ko payable (udhaar) rehta hai.
    date = models.DateField(default=timezone.localdate)
    dealer_name = models.CharField(max_length=200)
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="purchases")
    quantity = models.PositiveIntegerField(default=1)
    dealer_price = models.DecimalField(max_digits=14, decimal_places=2, help_text="Dealer price per item (Rs)")
    transport_labor = models.DecimalField(max_digits=14, decimal_places=2, default=0, help_text="Transportation-in / labor, total for this purchase (Rs)")
    paid_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0, help_text="Abhi dealer ko diya gaya amount (Rs)")
    paid_from = models.CharField(max_length=10, choices=[("cash", "Cash"), ("bank", "Bank")], default="cash")
    note = models.CharField(max_length=300, blank=True)

    @property
    def total_dealer_price(self):
        return self.dealer_price * self.quantity

    @property
    def total_cost(self):
        return self.total_dealer_price + self.transport_labor

    @property
    def unit_cost(self):
        if not self.quantity:
            return Decimal("0")
        return (self.total_cost / self.quantity).quantize(Decimal("0.01"))

    @property
    def payable_amount(self):
        due = self.total_cost - self.paid_amount
        return due if due > 0 else Decimal("0")

    def __str__(self):
        return f"{self.dealer_name} - {self.product} x{self.quantity} = Rs {self.total_cost}"
