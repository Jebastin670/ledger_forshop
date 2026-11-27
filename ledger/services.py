"""
Helper logic: bill-wise paid/unpaid status and bill filtering.

Paid / unpaid rule (oldest first):
  A customer's payments are applied to their OLDEST credit bills first.
  Cash bills are always "paid".
  Example: bills 1000, 2500; payments total 1700 ->
           bill 1 paid in full, bill 2 partly paid (700 of 2500).
"""
from decimal import Decimal

from django.db.models import Q, Sum

from .models import Bill, Payment

STATUS_CHOICES = [
    ("", "All"),
    ("paid", "Paid"),
    ("partial", "Partly paid"),
    ("unpaid", "Unpaid"),
]
TYPE_CHOICES = [("", "All"), ("cash", "Cash"), ("credit", "Credit")]


def paid_amounts():
    """Return {bill_id: amount paid so far} for every CREDIT bill (two queries)."""
    remaining = {
        row["customer"]: row["t"]
        for row in Payment.objects.order_by().values("customer").annotate(t=Sum("amount"))
    }
    paid = {}
    credit_bills = (
        Bill.objects.filter(payment_type=Bill.CREDIT)
        .order_by("customer_id", "date", "id")
        .values("id", "customer_id", "amount")
    )
    for b in credit_bills:
        available = remaining.get(b["customer_id"], Decimal("0"))
        applied = min(b["amount"], available)
        remaining[b["customer_id"]] = available - applied
        paid[b["id"]] = applied
    return paid


def bill_status(bill, paid):
    if bill.payment_type == Bill.CASH or paid >= bill.amount:
        return "paid"
    if paid <= 0:
        return "unpaid"
    return "partial"


def bill_rows(cleaned):
    """
    Apply filters (dict from BillFilterForm.cleaned_data) and return a list of
    {"bill", "paid", "due", "status"} dicts, newest first.
    """
    qs = Bill.objects.select_related("customer")

    q = (cleaned.get("q") or "").strip()
    if q:
        cond = (Q(customer__name__icontains=q) | Q(buyer_name__icontains=q)
                | Q(note__icontains=q))
        if q.isdigit() and len(q) <= 9:
            cond |= Q(pk=int(q))
        qs = qs.filter(cond)
    if cleaned.get("customer"):
        qs = qs.filter(customer=cleaned["customer"])
    if cleaned.get("date_from"):
        qs = qs.filter(date__date__gte=cleaned["date_from"])
    if cleaned.get("date_to"):
        qs = qs.filter(date__date__lte=cleaned["date_to"])
    if cleaned.get("payment_type"):
        qs = qs.filter(payment_type=cleaned["payment_type"])

    wanted_status = cleaned.get("status") or ""
    paid_map = paid_amounts()
    rows = []
    for b in qs:
        paid = b.amount if b.payment_type == Bill.CASH else paid_map.get(b.pk, Decimal("0"))
        status = bill_status(b, paid)
        if wanted_status and status != wanted_status:
            continue
        rows.append({"bill": b, "paid": paid, "due": b.amount - paid, "status": status})
    return rows


def balance_map():
    """{customer_id: amount owed} for all customers, using two queries."""
    zero = Decimal("0")
    billed = {
        r["customer"]: r["t"]
        for r in Bill.objects.filter(payment_type=Bill.CREDIT).order_by()
        .values("customer").annotate(t=Sum("amount"))
    }
    paid = {
        r["customer"]: r["t"]
        for r in Payment.objects.order_by().values("customer").annotate(t=Sum("amount"))
    }
    return {cid: billed.get(cid, zero) - paid.get(cid, zero) for cid in set(billed) | set(paid)}