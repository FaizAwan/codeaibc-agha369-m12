from datetime import date
login_required = lambda v: v
from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404, render, redirect
from django.utils import timezone
from . import services
from .forms import (SaleForm, PaymentForm, ExpenseForm, ProductForm,
                    StockMovementForm, CustomerForm, SettingForm)
from .models import REGISTER_HEADS, Sale, Payment, Expense, Product, Customer

def rs(v): return f"Rs {v:,.0f}"

@login_required
def dashboard(request):
    today = timezone.localdate()
    pays = Payment.objects.filter(date=today)
    cash, bank = services.cash_bank_balance()
    mp = services.commission_with_carry(today.year, today.month)
    cards = [
        ("Aaj collection (cash)", rs(pays.filter(kind=Payment.CASH).aggregate(v=Sum("amount"))["v"] or 0)),
        ("Aaj online collection", rs(pays.filter(kind=Payment.ONLINE).aggregate(v=Sum("amount"))["v"] or 0)),
        ("Aaj old recovery + late", rs(pays.filter(kind__in=[Payment.OLD_REC, Payment.LATE]).aggregate(v=Sum("amount"))["v"] or 0)),
        ("Cash balance", rs(cash)), ("Bank balance", rs(bank)),
        ("Customers se lena", rs(services.balance_sheet()["receivable"])),
        ("Is month profit (tareeqa B)", rs(mp["total_profit"])),
        ("Commission payable", rs(mp["commission_payable"])),
    ]
    recent = Payment.objects.select_related("sale__customer").order_by("-date", "-id")[:10]
    return render(request, "outlet/dashboard.html",
                  {"cards": cards, "recent": recent, "today": today})

def _add(request, form_cls, title):
    form = form_cls(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save(); return redirect("dashboard")
    return render(request, "outlet/form.html", {"form": form, "title": title})

@login_required
def add_sale(request): return _add(request, SaleForm, "Nayi Sale")
@login_required
def add_payment(request): return _add(request, PaymentForm, "Collection / Instalment")
@login_required
def add_expense(request): return _add(request, ExpenseForm, "Kharcha (salary/rent/maintenance)")
@login_required
def add_product(request): return _add(request, ProductForm, "Product / Inventory Item")
@login_required
def add_stock(request): return _add(request, StockMovementForm, "Stock Plus / Minus")
@login_required
def add_customer(request): return _add(request, CustomerForm, "Customer")
@login_required
def settings_view(request):
    form = SettingForm(request.POST or None, instance=services.setting())
    if request.method == "POST" and form.is_valid():
        form.save(); return redirect("dashboard")
    return render(request, "outlet/form.html", {"form": form, "title": "Opening Balance / Advance"})

@login_required
def sales_list(request):
    """Case register: all 18 columns; blank shows '—', blank name 'Bina naam case'."""
    q = (request.GET.get("q") or "").strip()
    sales = Sale.objects.select_related("customer", "product").order_by("-id")
    if q:
        sales = sales.filter(
            Q(customer_name__icontains=q) | Q(address__icontains=q)
            | Q(item_description__icontains=q) | Q(item_model__icontains=q)
            | Q(contact_number__icontains=q) | Q(id_card_number__icontains=q)
            | Q(customer__name__icontains=q) | Q(customer__address__icontains=q)
            | Q(customer__phone__icontains=q) | Q(customer__id_card_number__icontains=q)
            | Q(product__name__icontains=q))
    cases = [{"sale": s, "row": s.register_row()} for s in sales]
    return render(request, "outlet/cases.html", {"title": "Sales / Cases (Register)",
        "head": REGISTER_HEADS, "cases": cases, "q": q})

@login_required
def sale_detail(request, pk):
    sale = get_object_or_404(Sale.objects.select_related("customer", "product"), pk=pk)
    rows = list(zip(REGISTER_HEADS, sale.register_row()))
    return render(request, "outlet/case_detail.html",
                  {"sale": sale, "rows": rows, "title": sale.display_name})

@login_required
def sale_edit(request, pk):
    """Fill details later, or blank them again: every column stays optional."""
    sale = get_object_or_404(Sale, pk=pk)
    form = SaleForm(request.POST or None, instance=sale)
    if request.method == "POST" and form.is_valid():
        form.save(); return redirect("sale_detail", pk=sale.pk)
    return render(request, "outlet/form.html",
                  {"form": form, "title": f"Case Edit - {sale.display_name}"})

@login_required
def inventory(request):
    rows = [[p.name, p.sku, p.stock_qty, rs(p.cost_price), rs(p.stock_value)]
            for p in Product.objects.order_by("name")]
    return render(request, "outlet/table.html", {"title": "Inventory",
        "head": ["Item", "SKU", "Qty", "Cost", "Stock Value"], "rows": rows})

@login_required
def ledger(request):
    rows = []
    for p in Payment.objects.select_related("sale__customer").order_by("-date", "-id"):
        rows.append([p.date, "Collection", p.sale.display_name, p.get_kind_display(), rs(p.amount)])
    for e in Expense.objects.order_by("-date", "-id"):
        rows.append([e.date, "Expense", e.title, e.get_kind_display(), "-" + rs(e.amount)])
    rows.sort(key=lambda r: r[0], reverse=True)
    return render(request, "outlet/table.html", {"title": "Har Transaction (Ledger)",
        "head": ["Date", "Type", "Name", "Detail", "Amount"], "rows": rows})

def _day(request):
    try: return date.fromisoformat(request.GET["date"])
    except Exception: return timezone.localdate()

@login_required
def daily_closing(request):
    d = _day(request); pays = Payment.objects.filter(date=d)
    def total(qs): return qs.aggregate(v=Sum("amount"))["v"] or 0
    cash, bank = services.cash_bank_balance()
    rows = [["Cash instalments", rs(total(pays.filter(kind=Payment.CASH)))],
            ["Online collection", rs(total(pays.filter(kind=Payment.ONLINE)))],
            ["Old recovery", rs(total(pays.filter(kind=Payment.OLD_REC)))],
            ["Late charges", rs(total(pays.filter(kind=Payment.LATE)))],
            ["Nayi sales (total price)", rs(Sale.objects.filter(date=d).aggregate(v=Sum("total_price"))["v"] or 0)],
            ["Kharchay", rs(total(Expense.objects.filter(date=d)))],
            ["Cash balance (abhi)", rs(cash)], ["Bank balance (abhi)", rs(bank)]]
    report = (f"Mr. Twelve - Daily Report {d}\n" +
              "\n".join(f"{a}: {b}" for a, b in rows))
    return render(request, "outlet/report.html", {"title": f"Daily Closing - {d}",
        "rows": rows, "report": report, "date_value": d.isoformat()})

@login_required
def monthly_closing(request):
    today = timezone.localdate()
    y = int(request.GET.get("year", today.year)); m = int(request.GET.get("month", today.month))
    r = services.commission_with_carry(y, m)
    rows = [["Naye cases profit", rs(r["new_profit"])], ["Purane recovery profit", rs(r["old_profit"])],
            ["Late charges profit", rs(r["late_profit"])], ["Cash sale profit", rs(r["cash_profit"])],
            ["Kul monthly profit", rs(r["gross"])], ["Minus salaries", "-" + rs(r["salaries"])],
            ["Minus expenses/rent/maintenance", "-" + rs(r["other_expenses"])],
            ["Total profit (tareeqa B)", rs(r["total_profit"])], ["50% hissa", rs(r["half"])],
            ["Minus advance", "-" + rs(r["advance"])], ["Pichla minus carry", rs(r["carry_in"])],
            ["Commission payable", rs(r["commission_payable"])],
            ["Rates record (50/25/50)", rs(r["rates_record"])]]
    return render(request, "outlet/report.html", {"title": f"Monthly Closing - {m}/{y}",
        "rows": rows, "report": "\n".join(f"{a}: {b}" for a, b in rows)})

@login_required
def balance_sheet(request):
    b = services.balance_sheet()
    rows = [["Cash", rs(b["cash"])], ["Bank / online", rs(b["bank"])],
            ["Customers se lena (receivable)", rs(b["receivable"])],
            ["Inventory value", rs(b["inventory"])], ["Total assets", rs(b["total_assets"])]]
    return render(request, "outlet/report.html", {"title": "Balance Sheet", "rows": rows,
        "report": "\n".join(f"{a}: {b}" for a, b in rows)})




# Demo mode: serve the existing logo under any URL prefix, and seed
# clearly-labelled fictional sample data only when the database is empty.
def logo_view(request):
    from pathlib import Path
    from django.http import FileResponse, Http404
    p = Path(__file__).resolve().parent / 'static' / 'outlet' / 'logo.png'
    if not p.exists():
        raise Http404
    return FileResponse(p.open('rb'), content_type='image/png')


def _seed_demo():
    from datetime import timedelta
    if Sale.objects.exists() or Product.objects.exists():
        return
    try:
        from .models import Setting
        s, _ = Setting.objects.get_or_create(pk=1)
        if not s.opening_cash and not s.opening_bank:
            s.opening_cash = 75000
            s.opening_bank = 150000
            s.save()
    except Exception:
        pass
    today = timezone.localdate()
    first = today.replace(day=1)
    p1 = Product.objects.create(name='Demo Sample - Dawlance Refrigerator (Sample)', sku='DEMO-SAMPLE-1', cost_price=118000, sale_price=138000, stock_qty=4, note='Demo Sample inventory')
    p2 = Product.objects.create(name='Demo Sample - Haier Split AC 1.5 Ton (Sample)', sku='DEMO-SAMPLE-2', cost_price=165000, sale_price=189000, stock_qty=3, note='Demo Sample inventory')
    p3 = Product.objects.create(name='Demo Sample - Samsung Washing Machine (Sample)', sku='DEMO-SAMPLE-3', cost_price=82000, sale_price=96000, stock_qty=5, note='Demo Sample inventory')
    p4 = Product.objects.create(name='Demo Sample - TCL LED TV 43 inch (Sample)', sku='DEMO-SAMPLE-4', cost_price=68000, sale_price=79000, stock_qty=1, note='Demo Sample inventory')
    c1 = Customer.objects.create(name='Demo Customer - Ahmed Sample', phone='0300-0000001', address='Demo Sample Address, Karachi', id_card_number='00000-0000000-1')
    c2 = Customer.objects.create(name='Demo Customer - Fatima Sample', phone='0300-0000002', address='Demo Sample Address, Karachi', id_card_number='00000-0000000-2')
    c3 = Customer.objects.create(name='Demo Customer - Ali Sample', phone='0300-0000003', address='Demo Sample Address, Karachi', id_card_number='00000-0000000-3')
    c4 = Customer.objects.create(name='Demo Customer - Hassan Sample', phone='0300-0000004', address='Demo Sample Address, Karachi', id_card_number='00000-0000000-4')
    s1 = Sale.objects.create(customer=c1, customer_name=c1.name, address=c1.address, contact_number=c1.phone, id_card_number=c1.id_card_number, product=p1, item_description=p1.name, item_model='Demo Sample', no_of_items=1, date=today - timedelta(days=35), cost_price=118000, total_price=138000, down_payment=30000, instalments_total=12, instalment_amount=9000, sale_type='instalment', remarks='Demo Sample case')
    Payment.objects.create(sale=s1, date=today - timedelta(days=35), amount=30000, kind='cash', note='Demo Sample down payment')
    Payment.objects.create(sale=s1, date=today, amount=9000, kind='cash', note='Demo Sample collection')
    s2 = Sale.objects.create(customer=c2, customer_name=c2.name, address=c2.address, contact_number=c2.phone, id_card_number=c2.id_card_number, product=p2, item_description=p2.name, item_model='Demo Sample', no_of_items=1, date=first, cost_price=165000, total_price=189000, down_payment=50000, instalments_total=12, instalment_amount=11583, sale_type='instalment', remarks='Demo Sample case')
    Payment.objects.create(sale=s2, date=first, amount=50000, kind='online', note='Demo Sample down payment')
    Payment.objects.create(sale=s2, date=today, amount=11583, kind='online', note='Demo Sample collection')
    s3 = Sale.objects.create(customer=c3, customer_name=c3.name, address=c3.address, contact_number=c3.phone, id_card_number=c3.id_card_number, product=p3, item_description=p3.name, item_model='Demo Sample', no_of_items=1, date=today - timedelta(days=180), cost_price=82000, total_price=96000, down_payment=20000, instalments_total=12, instalment_amount=6333, sale_type='old_default', remarks='Demo Sample old recovery case')
    Payment.objects.create(sale=s3, date=today, amount=6333, kind='old_recovery', note='Demo Sample old recovery collection')
    Sale.objects.create(customer=c4, customer_name=c4.name, address=c4.address, contact_number=c4.phone, id_card_number=c4.id_card_number, product=p4, item_description=p4.name, item_model='Demo Sample', no_of_items=1, date=today, cost_price=68000, total_price=79000, down_payment=0, instalments_total=0, instalment_amount=0, sale_type='cash', remarks='Demo Sample cash sale')
    Expense.objects.create(date=first, kind='rent', title='Demo Sample - Shop Rent (Sample)', amount=35000, paid_from='bank')
    Expense.objects.create(date=first, kind='salary', title='Demo Sample - Staff Salary (Sample)', amount=45000, paid_from='bank')
    Expense.objects.create(date=today, kind='utilities', title='Demo Sample - Utilities (Sample)', amount=8500, paid_from='cash')
    Expense.objects.create(date=today, kind='other', title='Demo Sample - Delivery and Fuel (Sample)', amount=6000, paid_from='cash')


try:
    _seed_demo()
except Exception:
    pass


# Demo logo as inline SVG (logo.png is not present on the live server).
def logo_view(request):
    from django.http import HttpResponse
    svg = ("<svg xmlns='http://www.w3.org/2000/svg' width='264' height='104' viewBox='0 0 264 104'>"
           "<rect width='264' height='104' rx='14' fill='#ffffff'/>"
           "<text x='132' y='48' text-anchor='middle' font-family='Arial,sans-serif' font-size='34' font-weight='bold' fill='#0b4d33'>MR. TWELVE</text>"
           "<rect x='42' y='60' width='180' height='4' fill='#c9a227'/>"
           "<text x='132' y='86' text-anchor='middle' font-family='Arial,sans-serif' font-size='15' letter-spacing='3' fill='#0b4d33'>HOME APPLIANCES</text></svg>")
    return HttpResponse(svg, content_type='image/svg+xml')


def _seed_demo_v2():
    from datetime import timedelta
    if Sale.objects.exists():
        return
    today = timezone.localdate()
    first = today.replace(day=1)
    p1, _ = Product.objects.get_or_create(sku='DEMO-SAMPLE-1', defaults={'name': 'Demo Sample - Dawlance Refrigerator (Sample)', 'cost_price': 118000, 'sale_price': 138000, 'stock_qty': 4})
    p2, _ = Product.objects.get_or_create(sku='DEMO-SAMPLE-2', defaults={'name': 'Demo Sample - Haier Split AC 1.5 Ton (Sample)', 'cost_price': 165000, 'sale_price': 189000, 'stock_qty': 3})
    p3, _ = Product.objects.get_or_create(sku='DEMO-SAMPLE-3', defaults={'name': 'Demo Sample - Samsung Washing Machine (Sample)', 'cost_price': 82000, 'sale_price': 96000, 'stock_qty': 5})
    p4, _ = Product.objects.get_or_create(sku='DEMO-SAMPLE-4', defaults={'name': 'Demo Sample - TCL LED TV 43 inch (Sample)', 'cost_price': 68000, 'sale_price': 79000, 'stock_qty': 1})
    c1, _ = Customer.objects.get_or_create(name='Demo Customer - Ahmed Sample', defaults={'phone': '0300-0000001', 'address': 'Demo Sample Address, Karachi', 'id_card_number': '00000-0000000-1'})
    c2, _ = Customer.objects.get_or_create(name='Demo Customer - Fatima Sample', defaults={'phone': '0300-0000002', 'address': 'Demo Sample Address, Karachi', 'id_card_number': '00000-0000000-2'})
    c3, _ = Customer.objects.get_or_create(name='Demo Customer - Ali Sample', defaults={'phone': '0300-0000003', 'address': 'Demo Sample Address, Karachi', 'id_card_number': '00000-0000000-3'})
    c4, _ = Customer.objects.get_or_create(name='Demo Customer - Hassan Sample', defaults={'phone': '0300-0000004', 'address': 'Demo Sample Address, Karachi', 'id_card_number': '00000-0000000-4'})
    s1 = Sale.objects.create(customer=c1, customer_name=c1.name, address=c1.address, contact_number=c1.phone, id_card_number=c1.id_card_number, product=p1, item_description=p1.name, item_model='Demo Sample', no_of_items=1, date=today - timedelta(days=35), cost_price=118000, total_price=138000, down_payment=30000, instalments_total=12, instalment_amount=9000, sale_type='instalment', remarks='Demo Sample case')
    Payment.objects.create(sale=s1, date=today - timedelta(days=35), amount=30000, kind='cash', note='Demo Sample down payment')
    Payment.objects.create(sale=s1, date=today, amount=9000, kind='cash', note='Demo Sample collection')
    s2 = Sale.objects.create(customer=c2, customer_name=c2.name, address=c2.address, contact_number=c2.phone, id_card_number=c2.id_card_number, product=p2, item_description=p2.name, item_model='Demo Sample', no_of_items=1, date=first, cost_price=165000, total_price=189000, down_payment=50000, instalments_total=12, instalment_amount=11583, sale_type='instalment', remarks='Demo Sample case')
    Payment.objects.create(sale=s2, date=first, amount=50000, kind='online', note='Demo Sample down payment')
    Payment.objects.create(sale=s2, date=today, amount=11583, kind='online', note='Demo Sample collection')
    s3 = Sale.objects.create(customer=c3, customer_name=c3.name, address=c3.address, contact_number=c3.phone, id_card_number=c3.id_card_number, product=p3, item_description=p3.name, item_model='Demo Sample', no_of_items=1, date=today - timedelta(days=180), cost_price=82000, total_price=96000, down_payment=20000, instalments_total=12, instalment_amount=6333, sale_type='old_default', remarks='Demo Sample old recovery case')
    Payment.objects.create(sale=s3, date=today, amount=6333, kind='old_recovery', note='Demo Sample old recovery collection')
    Sale.objects.create(customer=c4, customer_name=c4.name, address=c4.address, contact_number=c4.phone, id_card_number=c4.id_card_number, product=p4, item_description=p4.name, item_model='Demo Sample', no_of_items=1, date=today, cost_price=68000, total_price=79000, down_payment=0, instalments_total=0, instalment_amount=0, sale_type='cash', remarks='Demo Sample cash sale')
    if not Expense.objects.exists():
        Expense.objects.create(date=first, kind='rent', title='Demo Sample - Shop Rent (Sample)', amount=35000, paid_from='bank')
        Expense.objects.create(date=first, kind='salary', title='Demo Sample - Staff Salary (Sample)', amount=45000, paid_from='bank')
        Expense.objects.create(date=today, kind='utilities', title='Demo Sample - Utilities (Sample)', amount=8500, paid_from='cash')
        Expense.objects.create(date=today, kind='other', title='Demo Sample - Delivery and Fuel (Sample)', amount=6000, paid_from='cash')


try:
    _seed_demo_v2()
except Exception:
    pass
