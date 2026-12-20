import csv
from base64 import b64decode
from datetime import date
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote

from django.contrib import messages
from django.contrib.auth.decorators import login_not_required
from django.contrib.auth.views import LoginView
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from . import services
from .forms import (CustomerForm, DealerPaymentForm, ExpenseForm, PaymentForm, ProductForm,
                    PurchaseForm, SaleForm, SettingForm, StockMovementForm)
from .models import (REGISTER_HEADS, Customer, Expense, Payment, Product, Purchase, Sale,
                     StockMovement)

# Every page needs a login: LoginRequiredMiddleware in settings.py does that for all views.
PER_PAGE = 25


def rs(v): return f"-Rs\u00a0{-v:,.0f}" if v < 0 else f"Rs\u00a0{v:,.0f}"
def total(qs, field="amount"): return qs.aggregate(v=Sum(field))["v"] or Decimal(0)


NAV = [
    ("Rozana", [("dashboard", "Home"), ("add_payment", "Collection"), ("add_sale", "Nayi sale"),
                ("add_expense", "Kharcha")]),
    ("Register", [("sales", "Cases"), ("customers", "Customers"), ("ledger", "Ledger")]),
    ("Stock", [("inventory", "Inventory"), ("add_stock", "Stock +/-"), ("purchasing", "Purchasing")]),
    ("Hisaab", [("daily_closing", "Daily closing"), ("monthly_closing", "Monthly profit"),
                ("balance_sheet", "Balance sheet"), ("settings", "Opening balance")]),
]
PARENT = {"sale_detail": "sales", "sale_edit": "sales", "add_customer": "customers",
          "add_product": "inventory", "purchase_add": "purchasing", "purchase_pay": "purchasing",
          "clear_demo": "settings"}


def shell(request):
    """Menu + current page for base.html."""
    name = request.resolver_match.url_name if request.resolver_match else ""
    return {"nav": NAV, "here": PARENT.get(name, name)}


class ShopLoginView(LoginView):
    """Login with a brake: 8 wrong passwords lock that name + address for 15 minutes."""
    template_name = "registration/login.html"
    redirect_authenticated_user = True

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        form.fields["username"].label = "Email"
        return form

    def _key(self):
        ip = self.request.META.get("HTTP_X_FORWARDED_FOR", self.request.META.get("REMOTE_ADDR", ""))
        return "login:" + quote(f"{ip}:{self.request.POST.get('username', '')[:80].lower()}", safe="")

    def post(self, request, *args, **kwargs):
        if cache.get(self._key(), 0) >= 8:
            messages.error(request, "Bohat zyada ghalat koshishein. 15 minute baad dobara login karein.")
            return redirect("login")
        return super().post(request, *args, **kwargs)

    def form_invalid(self, form):
        cache.set(self._key(), cache.get(self._key(), 0) + 1, 900)
        return super().form_invalid(form)

    def form_valid(self, form):
        cache.delete(self._key())
        return super().form_valid(form)


@login_not_required
def admin_login(request):
    """One login page (with the brake above) for the shop and the admin panel."""
    if request.user.is_authenticated: raise PermissionDenied
    return redirect(reverse("login") + "?next=" + quote(request.GET.get("next") or reverse("admin:index")))


@login_not_required
def logo_view(request):
    svg = ("<svg xmlns='http://www.w3.org/2000/svg' width='264' height='104' viewBox='0 0 264 104'>"
           "<rect width='264' height='104' rx='14' fill='#ffffff'/>"
           "<text x='132' y='48' text-anchor='middle' font-family='Arial,sans-serif' font-size='34' font-weight='bold' fill='#0b4d33'>MR. TWELVE</text>"
           "<rect x='42' y='60' width='180' height='4' fill='#c9a227'/>"
           "<text x='132' y='86' text-anchor='middle' font-family='Arial,sans-serif' font-size='15' letter-spacing='3' fill='#0b4d33'>HOME APPLIANCES</text></svg>")
    return HttpResponse(svg, content_type="image/svg+xml")


# ---------- helpers ----------
def _date(value):
    try: return date.fromisoformat(value or "")
    except ValueError: return None


def _page(request, items):
    """One page of a list + the current filters, so page links keep them."""
    page = Paginator(items, PER_PAGE).get_page(request.GET.get("page"))
    keep = request.GET.copy(); keep.pop("page", None)
    return {"page": page, "keep": keep.urlencode()}


def _csv(name, head, rows):
    """Download for Excel. A leading = + - @ is quoted so a typed name can never run as a formula."""
    r = HttpResponse("\ufeff", content_type="text/csv; charset=utf-8")
    r["Content-Disposition"] = f'attachment; filename="{name}-{timezone.localdate()}.csv"'
    w = csv.writer(r); w.writerow(head)
    for row in rows:
        w.writerow(["'" + c if isinstance(c, str) and c[:1] in ("=", "+", "-", "@", "\t", "\r") else c for c in row])
    return r


def _form(request, form, title, back, **extra):
    return render(request, "outlet/form.html", {"form": form, "title": title, "back": reverse(back), **extra},
                  status=422 if form.is_bound and form.errors else 200)


def _add(request, form_cls, title, done, back, initial=None):
    form = form_cls(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        form.save(); messages.success(request, done)
        return redirect(back)
    return _form(request, form, title, back)


def _cases():
    return Sale.objects.select_related("customer", "product").prefetch_related("payments")


# ---------- public page ----------
@login_not_required
def landing(request):
    return render(request, "outlet/landing.html")


@login_not_required
def shot(request, name):
    """Landing page pictures. The editor keeps text files only, so they are stored as base64."""
    if name not in ("home", "case", "phone"): raise Http404
    data = b64decode((Path(__file__).parent / "shots" / f"{name}.b64").read_text())
    return HttpResponse(data, content_type="image/webp", headers={"Cache-Control": "public, max-age=86400"})


# ---------- home ----------
def dashboard(request):
    today = timezone.localdate()
    pays = Payment.objects.filter(date=today)
    sheet = services.balance_sheet()
    month = services.commission_with_carry(today.year, today.month)
    due = sorted((s for s in _cases().exclude(sale_type=Sale.CASH) if s.total_outstanding > 0),
                 key=lambda s: s.total_outstanding, reverse=True)
    for s in due[:6]:
        s.paid_percent = max(0, min(100, int(s.total_amount_paid * 100 / s.price))) if s.price else 0
    return render(request, "outlet/dashboard.html", {
        "today": today, "cash": rs(sheet["cash"]), "bank": rs(sheet["bank"]),
        "day": [("Aaj collection (cash)", rs(total(pays.filter(kind=Payment.CASH)))),
                ("Aaj online collection", rs(total(pays.filter(kind=Payment.ONLINE)))),
                ("Aaj old recovery + late", rs(total(pays.filter(kind__in=[Payment.OLD_REC, Payment.LATE])))),
                ("Aaj kharcha", rs(total(Expense.objects.filter(date=today))))],
        "standing": [("Customers se lena", rs(sheet["receivable"]), "sales"),
                     ("Dealer payable (udhaar)", rs(sheet["dealer_payable"]), "purchasing"),
                     ("Is month profit (tareeqa B)", rs(month["total_profit"]), "monthly_closing"),
                     ("Commission payable", rs(month["commission_payable"]), "monthly_closing")],
        "due": due[:6], "due_count": len(due),
        "recent": Payment.objects.select_related("sale__customer").order_by("-date", "-id")[:8]})


# ---------- new entries ----------
def add_sale(request): return _add(request, SaleForm, "Nayi sale", "Sale save ho gayi.", "sales")
def add_expense(request): return _add(request, ExpenseForm, "Kharcha (salary/rent/maintenance)", "Kharcha save ho gaya.", "ledger")
def add_product(request): return _add(request, ProductForm, "Product / inventory item", "Product save ho gaya.", "inventory")
def add_stock(request): return _add(request, StockMovementForm, "Stock plus / minus", "Stock update ho gaya.", "inventory")
def add_customer(request): return _add(request, CustomerForm, "Naya customer", "Customer save ho gaya.", "customers")


def add_payment(request):
    """?sale=<id> opens the form with that case and its usual instalment filled in."""
    initial = {}
    pk = request.GET.get("sale", "")
    sale = _cases().filter(pk=pk).first() if pk.isascii() and pk.isdigit() and len(pk) < 10 else None
    if sale:
        initial = {"sale": sale, "kind": Payment.OLD_REC if sale.sale_type == Sale.OLD else Payment.CASH}
        usual = sale.instalment_amount_effective
        if usual and sale.balance_amount > 0:
            initial["amount"] = min(usual, sale.balance_amount).quantize(Decimal("1"))
    return _add(request, PaymentForm, "Collection / instalment", "Collection save ho gayi.", "ledger", initial)


def settings_view(request):
    form = SettingForm(request.POST or None, instance=services.setting())
    if request.method == "POST" and form.is_valid():
        form.save(); messages.success(request, "Opening balance save ho gaya.")
        return redirect("dashboard")
    return _form(request, form, "Opening balance / advance", "dashboard",
                 demo=request.user.is_staff and any(q.exists() for _, q in _demo()))


# ---------- cases ----------
SORTS = {"new": ("Nayi pehle", lambda s: -s.pk), "due": ("Zyada baqaya pehle", lambda s: -s.total_outstanding),
         "name": ("Naam (A-Z)", lambda s: s.display_name.lower())}


def sales_list(request):
    """Case register: all 18 columns; blank shows '—', blank name 'Bina naam case'."""
    q = (request.GET.get("q") or "").strip()
    kind, status, sort = (request.GET.get(k) or "" for k in ("type", "status", "sort"))
    sales = _cases()
    if q:
        sales = sales.filter(
            Q(customer_name__icontains=q) | Q(address__icontains=q)
            | Q(item_description__icontains=q) | Q(item_model__icontains=q)
            | Q(contact_number__icontains=q) | Q(id_card_number__icontains=q)
            | Q(customer__name__icontains=q) | Q(customer__address__icontains=q)
            | Q(customer__phone__icontains=q) | Q(customer__id_card_number__icontains=q)
            | Q(product__name__icontains=q))
    if kind in dict(Sale.TYPE): sales = sales.filter(sale_type=kind)
    sales = list(sales)
    # A cash sale is paid in full the day it is made.
    if status == "due": sales = [s for s in sales if s.sale_type != Sale.CASH and s.total_outstanding > 0]
    if status == "clear": sales = [s for s in sales if s.sale_type == Sale.CASH or s.total_outstanding <= 0]
    sales.sort(key=SORTS.get(sort, SORTS["new"])[1])
    if request.GET.get("export"):
        return _csv("cases", REGISTER_HEADS, (s.register_row() for s in sales))
    ctx = _page(request, sales)
    ctx["cases"] = [{"sale": s, "row": list(zip(REGISTER_HEADS, s.register_row()))} for s in ctx["page"]]
    return render(request, "outlet/cases.html", {**ctx, "head": REGISTER_HEADS, "q": q, "type": kind,
        "status": status, "sort": sort, "types": Sale.TYPE, "sorts": [(k, v[0]) for k, v in SORTS.items()]})


def sale_detail(request, pk):
    sale = get_object_or_404(_cases(), pk=pk)
    return render(request, "outlet/case_detail.html", {
        "sale": sale, "rows": list(zip(REGISTER_HEADS, sale.register_row())),
        "payments": sorted(sale.payments.all(), key=lambda p: (p.date, p.pk), reverse=True),
        "is_cash": sale.sale_type == Sale.CASH,
        "facts": [("Item price", rs(sale.price)), ("Total amount paid", rs(sale.total_amount_paid)),
                  ("Total outstanding", rs(sale.total_outstanding))]})


def sale_edit(request, pk):
    """Fill details later, or blank them again: every column stays optional."""
    sale = get_object_or_404(Sale, pk=pk)
    form = SaleForm(request.POST or None, instance=sale)
    if request.method == "POST" and form.is_valid():
        form.save(); messages.success(request, "Case update ho gaya.")
        return redirect("sale_detail", pk=sale.pk)
    return _form(request, form, "Case edit", "sales", kind="sale", pk=pk)


# ---------- edit / delete ----------
RECORDS = {"payment": (Payment, PaymentForm, "Collection", "ledger"),
           "expense": (Expense, ExpenseForm, "Kharcha", "ledger"),
           "customer": (Customer, CustomerForm, "Customer", "customers"),
           "product": (Product, ProductForm, "Product", "inventory"),
           "sale": (Sale, SaleForm, "Case", "sales")}


def _record(kind, pk):
    if kind not in RECORDS: raise Http404
    model, form_cls, label, back = RECORDS[kind]
    return get_object_or_404(model, pk=pk), form_cls, label, back


def record_edit(request, kind, pk):
    obj, form_cls, label, back = _record(kind, pk)
    form = form_cls(request.POST or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        form.save(); messages.success(request, f"{label} update ho gaya.")
        return redirect(back)
    return _form(request, form, f"{label} edit", back, kind=kind, pk=pk)


def record_delete(request, kind, pk):
    """Owner only (staff flag), and always through a page that says what goes with it."""
    if not request.user.is_staff: raise PermissionDenied
    obj, _, label, back = _record(kind, pk)
    note, blocked = "", False
    if kind == "sale":
        note = f"Is case ki {obj.payments.count()} collections bhi delete hongi."
    elif kind == "customer":
        note = "Is customer ke cases register mein rahenge."
    elif kind == "product" and (obj.purchases.exists() or obj.movements.exists()):
        blocked = True
        note = "Is product ki purchasing ya stock entries maujood hain, is liye delete nahi ho sakta. Stock 0 kar dein."
    if request.method == "POST" and not blocked:
        obj.delete(); messages.success(request, f"{label} delete ho gaya.")
        return redirect(back)
    return render(request, "outlet/confirm.html", {"title": f"{label} delete karein?", "what": str(obj),
        "note": note, "blocked": blocked, "back": reverse(back), "button": "Haan, delete karein"})


# ---------- demo data ----------
def _demo():
    """Only rows the old demo code made. Demo products with real entries on them are kept."""
    return [("cases", Sale.objects.filter(customer_name__startswith="Demo Customer")),
            ("kharchay", Expense.objects.filter(title__startswith="Demo Sample")),
            ("customers", Customer.objects.filter(name__startswith="Demo Customer")),
            ("products", Product.objects.filter(sku__startswith="DEMO-SAMPLE", purchases=None, movements=None))]


def clear_demo(request):
    if not request.user.is_staff: raise PermissionDenied
    if request.method == "POST":
        with transaction.atomic():
            for _, rows in _demo(): rows.delete()
        messages.success(request, "Demo data delete ho gaya. Ab opening balance check karein.")
        return redirect("settings")
    return render(request, "outlet/confirm.html", {"title": "Demo data delete karein?",
        "what": ", ".join(f"{rows.count()} {name}" for name, rows in _demo()),
        "note": "Demo cases par likhi gayi collections bhi delete hongi. Aap ki apni entries rahengi.",
        "back": reverse("settings"), "button": "Haan, demo data delete karein"})


# ---------- lists ----------
def customers(request):
    q = (request.GET.get("q") or "").strip()
    rows = Customer.objects.annotate(case_count=Count("sales")).order_by("name", "id")
    if q: rows = rows.filter(Q(name__icontains=q) | Q(phone__icontains=q) | Q(address__icontains=q) | Q(id_card_number__icontains=q))
    ctx = _page(request, rows)
    ctx["rows"] = [{"cells": [("Name", str(c)), ("Contact number", c.phone or "—"), ("ID card number", c.id_card_number or "—"),
                              ("Address", c.address or "—"), ("Cases", c.case_count)], "kind": "customer", "pk": c.pk} for c in ctx["page"]]
    return render(request, "outlet/table.html", {**ctx, "title": "Customers", "q": q, "search": "Name, contact, ID card ya address",
        "head": ["Name", "Contact number", "ID card number", "Address", "Cases"], "num": ["Cases"],
        "action": ("add_customer", "Naya customer")})


def inventory(request):
    q = (request.GET.get("q") or "").strip()
    rows = Product.objects.order_by("name", "id")
    if q: rows = rows.filter(Q(name__icontains=q) | Q(sku__icontains=q))
    value = sum((p.stock_value for p in rows), Decimal(0))
    ctx = _page(request, rows)
    ctx["rows"] = [{"cells": [("Item", p.name), ("SKU", p.sku or "—"), ("Qty", p.stock_qty), ("Cost", rs(p.cost_price)),
                              ("Sale price", rs(p.sale_price)), ("Stock value", rs(p.stock_value))],
                    "kind": "product", "pk": p.pk} for p in ctx["page"]]
    return render(request, "outlet/table.html", {**ctx, "title": "Inventory", "q": q, "search": "Item ya SKU",
        "head": ["Item", "SKU", "Qty", "Cost", "Sale price", "Stock value"], "num": ["Qty", "Cost", "Sale price", "Stock value"],
        "facts": [("Total stock value", rs(value))], "action": ("add_product", "Naya product")})


def _ledger_rows():
    """Everything that moves the cash or bank balance (same rules as services.cash_bank_balance)."""
    rows = []
    for p in Payment.objects.select_related("sale__customer"):
        rows.append((p.date, "Collection", p.sale.display_name, p.get_kind_display(), p.amount, "payment", p.pk))
    for s in Sale.objects.select_related("customer"):
        if s.down_payment: rows.append((s.date, "Advance", s.display_name, "Advance / down payment", s.down_payment, "sale", s.pk))
        if s.sale_type == Sale.CASH and s.total_price:
            rows.append((s.date, "Cash sale", s.display_name, s.item_description or "Cash sale", s.total_price, "sale", s.pk))
    for e in Expense.objects.all():
        rows.append((e.date, "Expense", e.title, f"{e.get_kind_display()} ({e.get_paid_from_display()})", -e.amount, "expense", e.pk))
    for p in Purchase.objects.select_related("product").filter(paid_amount__gt=0):
        rows.append((p.date, "Purchase", p.dealer_name, f"{p.product.name} ({p.get_paid_from_display()})", -p.paid_amount, "", p.pk))
    rows.sort(key=lambda r: (r[0] or date.min, r[6]), reverse=True)
    return rows


LEDGER_TYPES = ["Collection", "Advance", "Cash sale", "Expense", "Purchase"]


def ledger(request):
    q = (request.GET.get("q") or "").strip()
    kind, start, end = request.GET.get("type") or "", _date(request.GET.get("from")), _date(request.GET.get("to"))
    rows = [r for r in _ledger_rows()
            if (not q or q.lower() in f"{r[2]} {r[3]}".lower()) and (kind not in LEDGER_TYPES or r[1] == kind)
            and (not start or (r[0] and r[0] >= start)) and (not end or (r[0] and r[0] <= end))]
    if request.GET.get("export"):
        return _csv("ledger", ["Date", "Type", "Name", "Detail", "Amount"], ([r[0] or "", *r[1:5]] for r in rows))
    came = sum((r[4] for r in rows if r[4] > 0), Decimal(0))
    went = -sum((r[4] for r in rows if r[4] < 0), Decimal(0))
    ctx = _page(request, rows)
    ctx["rows"] = [{"cells": [("Name", r[2]), ("Date", r[0] or "—"), ("Type", r[1]), ("Detail", r[3]), ("Amount", rs(r[4]))],
                    "kind": r[5], "pk": r[6]} for r in ctx["page"]]
    return render(request, "outlet/table.html", {**ctx, "title": "Har transaction (ledger)", "q": q, "search": "Name ya detail",
        "head": ["Name", "Date", "Type", "Detail", "Amount"], "num": ["Amount"], "types": LEDGER_TYPES, "type": kind,
        "dates": True, "start": start, "end": end, "export": True,
        "facts": [("Aaya", rs(came)), ("Gaya", rs(went)), ("Farq", rs(came - went))],
        "action": ("add_payment", "Nayi collection")})


# ---------- closings ----------
def _report(request, title, rows, text=None, **extra):
    rows = [(r[0], r[1].replace("\u00a0", " "), *r[2:]) for r in rows]
    report = text or title + "\n" + "\n".join(f"{r[0]}: {r[1]}" for r in rows)
    return render(request, "outlet/report.html", {
        "title": title, "rows": [(r[0], r[1], len(r) > 2) for r in rows], "report": report.replace("\u00a0", " "),
        "share": "https://wa.me/?text=" + quote(report.replace("\u00a0", " ")), **extra})


def daily_closing(request):
    d = _date(request.GET.get("date")) or timezone.localdate()
    pays = Payment.objects.filter(date=d)
    cash, bank = services.cash_bank_balance()
    rows = [("Cash instalments", rs(total(pays.filter(kind=Payment.CASH)))),
            ("Online collection", rs(total(pays.filter(kind=Payment.ONLINE)))),
            ("Old recovery", rs(total(pays.filter(kind=Payment.OLD_REC)))),
            ("Late charges", rs(total(pays.filter(kind=Payment.LATE)))),
            ("Nayi sales (total price)", rs(total(Sale.objects.filter(date=d), "total_price"))),
            ("Kharchay", rs(total(Expense.objects.filter(date=d)))),
            ("Cash balance (abhi)", rs(cash), True), ("Bank balance (abhi)", rs(bank), True)]
    text = f"Mr. Twelve - Daily Report {d}\n" + "\n".join(f"{r[0]}: {r[1]}" for r in rows)
    return _report(request, "Daily closing", rows, text, day=d)


def monthly_closing(request):
    first = _date((request.GET.get("month") or "") + "-01")
    if not first:  # older links: ?year=2026&month=12
        try: first = date(int(request.GET["year"]), int(request.GET["month"]), 1)
        except (KeyError, ValueError, OverflowError): first = timezone.localdate().replace(day=1)
    y, m = first.year, first.month
    r = services.commission_with_carry(y, m)
    def minus(v): return rs(-v)
    rows = [("Naye cases profit", rs(r["new_profit"])), ("Purane recovery profit", rs(r["old_profit"])),
            ("Late charges profit", rs(r["late_profit"])), ("Cash sale profit", rs(r["cash_profit"])),
            ("Kul monthly profit", rs(r["gross"]), True), ("Minus salaries", minus(r["salaries"])),
            ("Minus expenses/rent/maintenance", minus(r["other_expenses"])),
            ("Total profit (tareeqa B)", rs(r["total_profit"]), True), ("50% share", rs(r["half"])),
            ("Minus advance", minus(r["advance"])), ("Pichla minus carry", rs(r["carry_in"])),
            ("Commission payable", rs(r["commission_payable"]), True),
            ("Rates record (50/25/50)", rs(r["rates_record"]))]
    text = f"Mr. Twelve - Monthly Closing {m}/{y}\n" + "\n".join(f"{x[0]}: {x[1]}" for x in rows)
    return _report(request, "Monthly profit", rows, text, month=f"{y:04d}-{m:02d}")


def balance_sheet(request):
    b = services.balance_sheet()
    return _report(request, "Balance sheet", [
        ("Cash", rs(b["cash"])), ("Bank / online", rs(b["bank"])),
        ("Customers se lena (receivable)", rs(b["receivable"])), ("Inventory value", rs(b["inventory"])),
        ("Total assets", rs(b["total_assets"]), True), ("Dealer ko dena (payable / udhaar)", rs(b["dealer_payable"]))])


# ---------- purchasing ----------
def purchasing(request):
    q = (request.GET.get("q") or "").strip()
    rows = Purchase.objects.select_related("product").order_by("-date", "-id")
    if q: rows = rows.filter(Q(dealer_name__icontains=q) | Q(product__name__icontains=q))
    ctx = _page(request, rows)
    ctx["rows"] = [{"cells": [("Dealer", p.dealer_name), ("Date", p.date), ("Item", p.product.name), ("Qty", p.quantity),
                              ("Dealer price/item", rs(p.dealer_price)), ("Transport/labor", rs(p.transport_labor)),
                              ("Total item cost", rs(p.total_cost)), ("Cost/item", rs(p.unit_cost)), ("Paid", rs(p.paid_amount)),
                              ("Dealer payable", rs(p.payable_amount))], "pay": p.pk if p.payable_amount else None} for p in ctx["page"]]
    return render(request, "outlet/table.html", {**ctx, "title": "Purchasing", "q": q, "search": "Dealer ya item",
        "head": ["Dealer", "Date", "Item", "Qty", "Dealer price/item", "Transport/labor", "Total item cost", "Cost/item", "Paid", "Dealer payable"],
        "num": ["Qty", "Dealer price/item", "Transport/labor", "Total item cost", "Cost/item", "Paid", "Dealer payable"],
        "facts": [("Dealer payable (udhaar)", rs(services.dealer_payable_total()))], "action": ("purchase_add", "Nayi purchase")})


def purchase_add(request):
    form = PurchaseForm(request.POST or None, initial={"date": timezone.localdate()})
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        total_cost = d["dealer_price"] * d["quantity"] + d["transport_labor"]
        unit_cost = (total_cost / d["quantity"]).quantize(Decimal("0.01"))
        with transaction.atomic():
            product = d["product"]
            if product is None:
                product = Product.objects.create(name=d["new_product_name"].strip(), cost_price=unit_cost,
                                                 sale_price=d["sale_price"] or unit_cost, stock_qty=0)
            else:
                # Stock below zero must not bend the average cost (or divide by zero).
                product = Product.objects.select_for_update().get(pk=product.pk)
                old_qty = max(product.stock_qty or 0, 0)
                product.cost_price = ((product.cost_price * old_qty + total_cost) / (old_qty + d["quantity"])).quantize(Decimal("0.01"))
                if d["sale_price"]: product.sale_price = d["sale_price"]
                product.save()
            purchase = Purchase.objects.create(product=product, **{k: d[k] for k in (
                "date", "dealer_name", "quantity", "dealer_price", "transport_labor", "paid_amount", "paid_from", "note")})
            StockMovement.objects.create(product=product, date=d["date"], qty_change=d["quantity"],
                                         note=("Purchase from " + d["dealer_name"])[:200])
        messages.success(request, f"Purchase save ho gaya: total item cost {rs(purchase.total_cost)}, paid {rs(purchase.paid_amount)} "
                                  f"balance se minus, dealer payable (udhaar) {rs(purchase.payable_amount)}.")
        return redirect("purchasing")
    return _form(request, form, "Purchasing: dealer se khareed", "purchasing")


def purchase_pay(request, pk):
    with transaction.atomic():
        purchase = get_object_or_404(Purchase.objects.select_for_update(), pk=pk)
        form = DealerPaymentForm(request.POST or None, purchase=purchase, initial={"amount": purchase.payable_amount})
        if request.method == "POST" and form.is_valid():
            purchase.paid_amount += form.cleaned_data["amount"]
            purchase.save(update_fields=["paid_amount"])
            messages.success(request, f"Dealer ko {rs(form.cleaned_data['amount'])} ki payment save ho gayi.")
            return redirect("purchasing")
    return _form(request, form, "Dealer payment", "purchasing",
                 intro=f"{purchase.dealer_name}: baqi {rs(purchase.payable_amount)}. Ye amount {purchase.get_paid_from_display().lower()} balance se minus hoga.")
