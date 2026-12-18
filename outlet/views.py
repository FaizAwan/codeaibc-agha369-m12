from datetime import date
from django.contrib.auth.decorators import login_required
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
