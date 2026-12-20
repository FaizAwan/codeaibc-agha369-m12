from datetime import date
from decimal import Decimal as D

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import Client, TestCase, override_settings

from . import services
from .models import Customer, Expense, Payment, Product, Purchase, Sale, StockMovement


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])  # fast, tests only
class Base(TestCase):
    def setUp(self):
        cache.clear()
        self.owner = User.objects.create_superuser("owner", password="long-pass-1212")
        self.staff = User.objects.create_user("helper", password="long-pass-1212")
        self.client.force_login(self.owner)
        s = services.setting(); s.opening_cash, s.opening_bank = 1000, 2000; s.save()
        self.fridge = Product.objects.create(name="Fridge", sku="F1", cost_price=100, sale_price=150, stock_qty=2)
        self.case = Sale.objects.create(customer_name="Ali", item_description="Fridge", cost_price=100, total_price=1300,
                                        down_payment=100, instalments_total=12, date=date(2026, 12, 1))
        self.pay = Payment.objects.create(sale=self.case, amount=100, kind="cash", date=date(2026, 12, 5))


class Access(Base):
    PAGES = ["dashboard/", "sales/", "customers/", "inventory/", "ledger/", "closing/daily/", "closing/monthly/", "balance-sheet/",
             "purchasing/", "purchasing/add/", "sale/add/", "collection/add/", "expense/add/", "customer/add/", "inventory/add/",
             "inventory/move/", "settings/", "settings/clear-demo/", "accounts/password_change/"]

    def test_login_needed_everywhere(self):
        for p in self.PAGES:
            r = Client().get("/" + p)
            self.assertEqual(r.status_code, 302, p); self.assertIn("/accounts/login/", r["Location"])
        self.assertEqual(Client().get("/accounts/login/").status_code, 200)
        self.assertContains(Client().get("/"), "/accounts/login/")
        for s in ("home", "case", "phone"): self.assertEqual(Client().get(f"/shot/{s}.webp").content[8:12], b"WEBP")
        self.assertEqual(Client().get("/logo.png").status_code, 200)

    def test_every_page_opens(self):
        pages = self.PAGES + [f"sales/{self.case.pk}/", f"sales/{self.case.pk}/edit/", f"edit/payment/{self.pay.pk}/", f"delete/sale/{self.case.pk}/",
                              "sales/?q=ali&type=instalment&status=due&sort=due", "sales/?export=1", "ledger/?export=1", "ledger/?from=2026-12-01&to=bad&type=Expense",
                              f"collection/add/?sale={self.case.pk}", "collection/add/?sale=abc", "closing/monthly/?year=x&month=99",
                              "closing/monthly/?month=2026-12", "closing/monthly/?year=2026&month=11", "closing/daily/?date=junk", "sales/?page=999"]
        for p in pages: self.assertEqual(self.client.get("/" + p).status_code, 200, p)

    def test_admin_lists_open(self):
        Purchase.objects.create(dealer_name="D", product=self.fridge, quantity=1, dealer_price=10)
        for m in ("sale", "payment", "customer", "product", "expense", "purchase", "stockmovement", "setting"):
            self.assertEqual(self.client.get(f"/admin/outlet/{m}/?o=1").status_code, 200, m)
        self.assertContains(self.client.get("/admin/"), "outlet/admin.css")

    def test_helper_cannot_delete_or_open_admin(self):
        c = Client(); c.force_login(self.staff)
        self.assertEqual(c.post(f"/delete/sale/{self.case.pk}/").status_code, 403)
        self.assertEqual(c.post("/settings/clear-demo/").status_code, 403)
        self.assertEqual(c.get("/admin/", follow=True).status_code, 403)
        self.assertTrue(Sale.objects.filter(pk=self.case.pk).exists())

    def test_wrong_password_brake(self):
        c = Client()
        for _ in range(8): c.post("/accounts/login/", {"username": "owner", "password": "no"})
        c.post("/accounts/login/", {"username": "owner", "password": "long-pass-1212"})
        self.assertNotIn("_auth_user_id", c.session)


class Csrf(Base):
    """The live sandbox sends neither Origin nor Referer."""
    def post(self, token=True, **extra):
        c = Client(enforce_csrf_checks=True); c.force_login(self.owner)
        c.get("/customer/add/", secure=True)
        data = {"name": "Sara"}
        if token: data["csrfmiddlewaretoken"] = c.cookies["csrftoken"].value
        return c.post("/customer/add/", data, secure=True, **extra).status_code

    def test_saves_without_referer(self): self.assertEqual(self.post(), 302)
    def test_token_still_required(self): self.assertEqual(self.post(token=False), 403)
    def test_foreign_referer_refused(self): self.assertEqual(self.post(HTTP_REFERER="https://evil.example/"), 403)


class Money(Base):
    def test_register_figures(self):
        self.assertEqual((self.case.total_amount_paid, self.case.balance_amount, self.case.balance_instalments), (200, 1100, 11))
        Payment.objects.create(sale=self.case, amount=50, kind="late_charge")
        case = Sale.objects.get(pk=self.case.pk); case.surcharge = D(80)
        self.assertEqual((case.paid, case.total_instalments_paid, case.surcharge_remaining, case.total_outstanding), (100, 1, 30, 1130))

    def test_ledger_explains_the_balance(self):
        Sale.objects.create(sale_type="cash", total_price=500, cost_price=400)
        Expense.objects.create(title="Rent", amount=70, paid_from="bank")
        Purchase.objects.create(dealer_name="D", product=self.fridge, quantity=1, dealer_price=90, paid_amount=40)
        from .views import _ledger_rows
        cash, bank = services.cash_bank_balance()
        self.assertEqual(3000 + sum(r[4] for r in _ledger_rows()), cash + bank)

    def test_collection_form_prefills_and_saves(self):
        r = self.client.get(f"/collection/add/?sale={self.case.pk}")
        self.assertEqual(r.context["form"].initial["amount"], 100)
        self.client.post("/collection/add/", {"sale": self.case.pk, "date": "2026-12-20", "kind": "online", "amount": "250"})
        self.assertEqual(Sale.objects.get(pk=self.case.pk).balance_amount, 850)
        self.assertEqual(self.client.post("/collection/add/", {"sale": self.case.pk, "date": "2026-12-20", "kind": "cash", "amount": "-5"}).status_code, 422)

    def test_blank_sale_still_saves(self):
        self.client.post("/sale/add/", {"sale_type": "cash"})
        self.assertTrue(Sale.objects.filter(sale_type="cash", total_price=None).exists())

    def test_edit_keeps_the_date(self):
        self.assertContains(self.client.get(f"/sales/{self.case.pk}/edit/"), 'value="2026-12-01"')

    def test_purchase_average_cost_then_dealer_payment(self):
        self.client.post("/purchasing/add/", {"date": "2026-12-20", "dealer_name": "Dealer", "product": self.fridge.pk, "quantity": 2,
                                              "dealer_price": 190, "transport_labor": 20, "paid_amount": 100, "paid_from": "cash"})
        self.fridge.refresh_from_db(); p = Purchase.objects.get()
        self.assertEqual((self.fridge.stock_qty, self.fridge.cost_price, p.payable_amount), (4, 150, 300))
        self.assertEqual(self.client.post(f"/purchasing/{p.pk}/pay/", {"amount": 301}).status_code, 422)
        self.client.post(f"/purchasing/{p.pk}/pay/", {"amount": 300}); p.refresh_from_db()
        self.assertEqual(p.payable_amount, 0)

    def test_product_with_history_is_kept(self):
        StockMovement.objects.create(product=self.fridge, qty_change=1)
        self.client.post(f"/delete/product/{self.fridge.pk}/")
        self.assertTrue(Product.objects.filter(pk=self.fridge.pk).exists())

    def test_clear_demo_keeps_real_rows(self):
        demo = Sale.objects.create(customer_name="Demo Customer - Cash Sample", total_price=5)
        Customer.objects.create(name="Demo Customer - A"); Customer.objects.create(name="Real")
        Expense.objects.create(title="Demo Sample - Rent", amount=5); Expense.objects.create(title="Rent", amount=5)
        self.client.post("/settings/clear-demo/")
        self.assertFalse(Sale.objects.filter(pk=demo.pk).exists()); self.assertTrue(Sale.objects.filter(pk=self.case.pk).exists())
        self.assertEqual((Customer.objects.count(), Expense.objects.count(), Product.objects.count()), (1, 1, 1))

    def test_csv_formula_is_quoted(self):
        Sale.objects.create(customer_name="=1+1")
        self.assertIn("'=1+1", self.client.get("/sales/?export=1").content.decode())

