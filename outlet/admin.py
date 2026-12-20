from django.contrib import admin
from .models import Setting, Product, StockMovement, Customer, Sale, Payment, Expense
for m in (Setting, Product, StockMovement, Customer, Sale, Payment, Expense):
    admin.site.register(m)
