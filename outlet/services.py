"""All money calculations in one place (owner's confirmed rules)."""
from decimal import Decimal
from django.db.models import Sum
from .models import Sale, Payment, Expense, Product, Setting, Purchase

D = Decimal
ZERO = D(0)

def setting():
    obj, _ = Setting.objects.get_or_create(pk=1)
    return obj

def cash_bank_balance():
    s = setting()
    cash_in = Payment.objects.filter(kind__in=[Payment.CASH, Payment.OLD_REC, Payment.LATE]) \
        .aggregate(v=Sum("amount"))["v"] or ZERO
    bank_in = Payment.objects.filter(kind=Payment.ONLINE).aggregate(v=Sum("amount"))["v"] or ZERO
    down = Sale.objects.aggregate(v=Sum("down_payment"))["v"] or ZERO
    cash_sales = Sale.objects.filter(sale_type=Sale.CASH).aggregate(v=Sum("total_price"))["v"] or ZERO
    exp_cash = Expense.objects.filter(paid_from="cash").aggregate(v=Sum("amount"))["v"] or ZERO
    exp_bank = Expense.objects.filter(paid_from="bank").aggregate(v=Sum("amount"))["v"] or ZERO
    pur_cash = Purchase.objects.filter(paid_from="cash").aggregate(v=Sum("paid_amount"))["v"] or ZERO
    pur_bank = Purchase.objects.filter(paid_from="bank").aggregate(v=Sum("paid_amount"))["v"] or ZERO
    cash = s.opening_cash + cash_in + down + cash_sales - exp_cash - pur_cash
    down_online=Sale.objects.filter(payment_method='online').exclude(sale_type=Sale.CASH).aggregate(v=Sum('down_payment'))['v'] or ZERO
    online_sales=Sale.objects.filter(sale_type=Sale.CASH,payment_method='online').aggregate(v=Sum('total_price'))['v'] or ZERO
    #bank=bank+down_online+online_sales
    bank = s.opening_bank + bank_in - exp_bank - pur_bank
    cash=cash-down_online-online_sales;bank=bank+down_online+online_sales;return   cash,bank

def month_profit(year, month):
    """Tareeqa B: expenses+salaries off FULL monthly profit, then 50%,
    then minus Rs 60,000 advance. Minus balance carries forward."""
    pays = Payment.objects.filter(date__year=year, date__month=month).select_related("sale")
    new_profit = sum((p.profit_portion for p in pays
                      if p.kind != Payment.LATE and p.sale.sale_type != Sale.OLD
                      and p.kind != Payment.OLD_REC), ZERO)
    old_profit = sum((p.profit_portion for p in pays
                      if p.kind != Payment.LATE and (p.sale.sale_type == Sale.OLD
                      or p.kind == Payment.OLD_REC)), ZERO)
    late_profit = sum((p.profit_portion for p in pays if p.kind == Payment.LATE), ZERO)
    cash_sales = Sale.objects.filter(sale_type=Sale.CASH, date__year=year, date__month=month)
    cash_profit = sum((s.total_profit for s in cash_sales), ZERO)  # full profit same month
    gross = new_profit + old_profit + late_profit + cash_profit
    exps = Expense.objects.filter(date__year=year, date__month=month)
    salaries = exps.filter(kind=Expense.SALARY).aggregate(v=Sum("amount"))["v"] or ZERO
    other_exp = (exps.aggregate(v=Sum("amount"))["v"] or ZERO) - salaries
    total_profit = gross - salaries - other_exp
    half = total_profit * D("0.50")
    advance = setting().monthly_advance
    commission = half - advance
    rates_record = (new_profit * D("0.50") + old_profit * D("0.25")
                    + late_profit * D("0.50") + cash_profit * D("0.50"))
    return dict(new_profit=new_profit, old_profit=old_profit, late_profit=late_profit,
                cash_profit=cash_profit, gross=gross, salaries=salaries,
                other_expenses=other_exp, total_profit=total_profit, half=half,
                advance=advance, commission=commission, rates_record=rates_record)

def commission_with_carry(year, month):
    """Add previous months' minus balance (carry forward, never zeroed).
    Walks from the first recorded month up to the requested month."""
    first = Payment.objects.order_by("date").values_list("date", flat=True).first()
    carry, y, m = ZERO, year, month
    if first:
        y, m = first.year, first.month
    result = month_profit(year, month)
    while (y, m) < (year, month):
        c = month_profit(y, m)["commission"] + carry
        carry = c if c < 0 else ZERO
        m += 1
        if m > 12: m, y = 1, y + 1
    result["carry_in"] = carry
    result["commission_payable"] = result["commission"] + carry
    return result

def balance_sheet():
    cash, bank = cash_bank_balance()
    # Receivable = Total Outstanding (Balance Amount + remaining Surcharge).
    receivable = sum((s.total_outstanding for s in Sale.objects.exclude(sale_type=Sale.CASH)
                      if s.total_outstanding > 0), ZERO)
    inventory = sum((p.stock_value for p in Product.objects.all()), ZERO)
    return dict(cash=cash, bank=bank, receivable=receivable, inventory=inventory,
                total_assets=cash + bank + receivable + inventory, dealer_payable=dealer_payable_total())


def dealer_payable_total():
    # Dealer ko total udhaar: har purchase ka (total cost - paid amount).
    return sum((p.payable_amount for p in Purchase.objects.all()), ZERO)
    