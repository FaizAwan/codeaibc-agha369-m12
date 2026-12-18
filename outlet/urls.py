from django.urls import path
from . import views
urlpatterns = [
    path("", views.dashboard, name="dashboard"),
  path("logo.png", views.logo_view, name="logo"),
    path("sale/add/", views.add_sale, name="add_sale"),
    path("sales/", views.sales_list, name="sales"),
    path("sales/<int:pk>/", views.sale_detail, name="sale_detail"),
    path("sales/<int:pk>/edit/", views.sale_edit, name="sale_edit"),
    path("collection/add/", views.add_payment, name="add_payment"),
    path("expense/add/", views.add_expense, name="add_expense"),
    path("customer/add/", views.add_customer, name="add_customer"),
    path("inventory/", views.inventory, name="inventory"),
    path("inventory/add/", views.add_product, name="add_product"),
    path("inventory/move/", views.add_stock, name="add_stock"),
    path("ledger/", views.ledger, name="ledger"),
    path("closing/daily/", views.daily_closing, name="daily_closing"),
    path("closing/monthly/", views.monthly_closing, name="monthly_closing"),
    path("balance-sheet/", views.balance_sheet, name="balance_sheet"),
    path("settings/", views.settings_view, name="settings"),
  path("purchasing/", views.purchasing, name="purchasing"),
  path("purchasing/add/", views.purchase_add, name="purchase_add"),
]
