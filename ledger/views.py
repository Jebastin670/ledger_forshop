import csv
import re
from decimal import Decimal
from urllib.parse import quote

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q, Sum
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from .forms import BillFilterForm, DateRangeForm, ExpenseForm
from .models import Bill, Customer, Expense, Payment
from .permissions import is_owner, owner_required
from .services import bill_rows


def _sum(qs, field="amount"):
    return qs.aggregate(t=Sum(field))["t"] or Decimal("0")


@login_required
def home(request):
    today = timezone.localdate()
    if not is_owner(request.user):
        return render(request, "ledger/staff_home.html", {
            "today": today,
            "my_bills": Bill.objects.filter(
                created_by=request.user, date__date=today).select_related("customer")[:15],
            "my_payments": Payment.objects.filter(
                created_by=request.user, date__date=today).select_related("customer")[:15],
        })
    month_start = today.replace(day=1)
    todays_bills = Bill.objects.filter(date__date=today)

    cash_today = _sum(todays_bills.filter(payment_type=Bill.CASH))
    credit_today = _sum(todays_bills.filter(payment_type=Bill.CREDIT))
    received_today = _sum(Payment.objects.filter(date__date=today))

    total_outstanding = (
        _sum(Bill.objects.filter(payment_type=Bill.CREDIT)) - _sum(Payment.objects.all())
    )

    # This month: sales (cash + credit bills) vs running expenses
    sales_month = _sum(Bill.objects.filter(date__date__gte=month_start))
    expenses_month = _sum(Expense.objects.filter(date__gte=month_start))
    expenses_today = _sum(Expense.objects.filter(date=today))

    # Fine for a small shop (a few hundred customers). Optimise later if needed.
    dues = [(c, c.balance) for c in Customer.objects.all()]
    top_dues = sorted([d for d in dues if d[1] > 0], key=lambda d: d[1], reverse=True)[:8]
    over_limit_count = sum(1 for c, b in dues if c.credit_limit > 0 and b > c.credit_limit)

    context = {
        "today": today,
        "cash_today": cash_today,
        "credit_today": credit_today,
        "received_today": received_today,
        "total_outstanding": total_outstanding,
        "sales_month": sales_month,
        "expenses_month": expenses_month,
        "expenses_today": expenses_today,
        "net_month": sales_month - expenses_month,
        "top_dues": top_dues,
        "over_limit_count": over_limit_count,
        "recent_bills": Bill.objects.select_related("customer")[:8],
    }
    return render(request, "ledger/home.html", context)


# ---------- Fast customer search ----------

@login_required
def customers(request):
    """Customer page with live search box (starts after 2 letters)."""
    return render(request, "ledger/customers.html")


@login_required
def customer_search(request):
    """JSON endpoint: ?q=ra  -> up to 10 customers matching name or phone."""
    q = request.GET.get("q", "").strip()
    if len(q) < 2:
        return JsonResponse({"results": []})

    matches = Customer.objects.filter(Q(name__icontains=q) | Q(phone__icontains=q))[:10]
    results = []
    for c in matches:
        balance = c.balance
        results.append({
            "id": c.pk,
            "name": c.name,
            "phone": c.phone,
            "is_walkin_book": c.is_walkin_book,
            "balance": str(balance),
            "credit_limit": str(c.credit_limit),
            "over_limit": c.credit_limit > 0 and balance > c.credit_limit,
            "url": reverse("customer_statement", args=[c.pk]),
        })
    return JsonResponse({"results": results})


# ---------- Expenses ----------

@owner_required
def expenses(request):
    if request.method == "POST":
        form = ExpenseForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Expense saved.")
            return redirect("expenses")
    else:
        form = ExpenseForm()

    today = timezone.localdate()
    month_qs = Expense.objects.filter(date__gte=today.replace(day=1))
    labels = dict(Expense.CATEGORIES)
    by_category = [
        {"label": labels.get(row["category"], row["category"]), "total": row["total"]}
        for row in month_qs.values("category").annotate(total=Sum("amount")).order_by("-total")
    ]

    return render(request, "ledger/expenses.html", {
        "form": form,
        "today": today,
        "month_total": _sum(month_qs),
        "by_category": by_category,
        "recent": Expense.objects.all()[:20],
    })


# ---------- Bills: search and filters ----------

MAX_ROWS_ON_SCREEN = 300


@owner_required
def bills(request):
    form = BillFilterForm(request.GET or None)
    rows, summary = [], None
    if not form.is_bound:
        rows = bill_rows({})
    elif form.is_valid():
        rows = bill_rows(form.cleaned_data)
    # (a bound but invalid form shows its errors and no rows)

    summary = {
        "count": len(rows),
        "total": sum((r["bill"].amount for r in rows), Decimal("0")),
        "due": sum((r["due"] for r in rows), Decimal("0")),
    }
    return render(request, "ledger/bills.html", {
        "form": form,
        "rows": rows[:MAX_ROWS_ON_SCREEN],
        "truncated": len(rows) > MAX_ROWS_ON_SCREEN,
        "summary": summary,
        "querystring": request.GET.urlencode(),
    })


# ---------- Customer statement (print / save as PDF / WhatsApp) ----------

@login_required
def customer_statement(request, pk):
    customer = get_object_or_404(Customer, pk=pk)
    form = DateRangeForm(request.GET or None)
    date_from = date_to = None
    if form.is_valid():
        date_from = form.cleaned_data.get("date_from")
        date_to = form.cleaned_data.get("date_to")

    opening = Decimal("0")
    rows = []
    for row in customer.ledger():
        day = timezone.localtime(row["date"]).date()
        if date_from and day < date_from:
            opening = row["balance"]      # balance carried in from before the period
            continue
        if date_to and day > date_to:
            continue
        rows.append(row)

    closing = rows[-1]["balance"] if rows else opening
    shop_name = getattr(settings, "SHOP_NAME", "Shop Ledger")
    today = timezone.localdate()

    if closing > 0:
        text = (f"Hello {customer.name}, your balance at {shop_name} is "
                f"Rs {closing:,.2f} as of {today:%d %b %Y}. Thank you.")
    else:
        text = f"Hello {customer.name}, you have no pending balance at {shop_name}. Thank you."
    digits = re.sub(r"\D", "", customer.phone or "")
    if len(digits) == 10:
        digits = "91" + digits           # India country code
    whatsapp_url = f"https://wa.me/{digits}?text={quote(text)}"

    return render(request, "ledger/statement.html", {
        "customer": customer,
        "form": form,
        "rows": rows,
        "show_opening": bool(date_from),
        "opening": opening,
        "closing": closing,
        "total_billed": sum((r["debit"] for r in rows), Decimal("0")),
        "total_paid": sum((r["credit"] for r in rows), Decimal("0")),
        "date_from": date_from,
        "date_to": date_to,
        "today": today,
        "shop_name": shop_name,
        "shop_phone": getattr(settings, "SHOP_PHONE", ""),
        "whatsapp_url": whatsapp_url,
    })


# ---------- Export to CSV (opens directly in Excel) ----------

def _safe(value):
    """Stop spreadsheet formulas: text starting with = + - @ gets a leading quote."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@"):
        return "'" + value
    return value


def _csv_response(filename, header, rows):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response.write("\ufeff")            # BOM so Excel reads the file as UTF-8
    writer = csv.writer(response)
    writer.writerow(header)
    for row in rows:
        writer.writerow([_safe(v) for v in row])
    return response


def _stamp():
    return timezone.localdate().isoformat()


@owner_required
def export_page(request):
    today = timezone.localdate()
    form = DateRangeForm(initial={"date_from": today.replace(day=1), "date_to": today})
    return render(request, "ledger/export.html", {"form": form})


@owner_required
def export_bills(request):
    form = BillFilterForm(request.GET)
    rows = bill_rows(form.cleaned_data if form.is_valid() else {})
    data = []
    for r in rows:
        b = r["bill"]
        data.append([
            b.pk, timezone.localtime(b.date).strftime("%Y-%m-%d %H:%M"),
            b.customer.name, b.buyer_name, b.get_payment_type_display(),
            b.amount, r["paid"], r["due"], r["status"].title(),
            b.note, "Yes" if b.image else "No",
        ])
    return _csv_response(
        f"bills_{_stamp()}.csv",
        ["Bill no", "Date", "Customer", "Buyer name", "Type", "Amount",
         "Paid", "Due", "Status", "Note", "Photo saved"],
        data)


def _date_range(request):
    form = DateRangeForm(request.GET)
    if form.is_valid():
        return form.cleaned_data.get("date_from"), form.cleaned_data.get("date_to")
    return None, None


@owner_required
def export_payments(request):
    date_from, date_to = _date_range(request)
    qs = Payment.objects.select_related("customer")
    if date_from:
        qs = qs.filter(date__date__gte=date_from)
    if date_to:
        qs = qs.filter(date__date__lte=date_to)
    data = [[p.pk, timezone.localtime(p.date).strftime("%Y-%m-%d %H:%M"),
             p.customer.name, p.amount, p.get_mode_display(), p.note] for p in qs]
    return _csv_response(f"payments_{_stamp()}.csv",
                         ["Payment no", "Date", "Customer", "Amount", "Mode", "Note"], data)


@owner_required
def export_expenses(request):
    date_from, date_to = _date_range(request)
    qs = Expense.objects.all()
    if date_from:
        qs = qs.filter(date__gte=date_from)
    if date_to:
        qs = qs.filter(date__lte=date_to)
    data = [[e.pk, e.date.isoformat(), e.get_category_display(), e.amount, e.note] for e in qs]
    return _csv_response(f"expenses_{_stamp()}.csv",
                         ["Expense no", "Date", "Category", "Amount", "Note"], data)


@owner_required
def export_customers(request):
    data = []
    for c in Customer.objects.all():
        kind = "Walk-in book" if c.is_walkin_book else ("Regular" if c.is_regular else "Other")
        data.append([c.name, c.phone, c.address, kind, c.credit_limit, c.balance])
    return _csv_response(f"customer_balances_{_stamp()}.csv",
                         ["Customer", "Phone", "Address", "Type", "Credit limit", "Outstanding"],
                         data)


# ---------- Counter pages (work with the offline queue, see static/ledger/js) ----------

@login_required
def new_bill(request):
    return render(request, "ledger/new_bill.html")


@login_required
def new_payment(request):
    return render(request, "ledger/new_payment.html")


def service_worker(request):
    """Served from the site root so it can cache the counter pages for offline use."""
    response = render(request, "ledger/sw.js", content_type="application/javascript")
    response["Service-Worker-Allowed"] = "/"
    response["Cache-Control"] = "no-cache"
    return response