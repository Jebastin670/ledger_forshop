"""
JSON endpoints used by the counter pages and the offline queue.

Every saved entry carries a random `client_id` made on the phone. If an upload
is retried (weak connection, timeout) the server recognises the id and returns
the existing record instead of saving a duplicate.
"""
from datetime import timedelta

from django.db import IntegrityError
from django.http import JsonResponse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.http import require_GET, require_POST

from .forms import BillEntryForm, PaymentEntryForm
from .models import Bill, Customer, Payment
from .permissions import api_login_required
from .services import balance_map


@require_GET
@api_login_required
def customers(request):
    """Whole customer list; the phone keeps a copy so search works offline."""
    balances = balance_map()
    data = []
    for c in Customer.objects.exclude(name=Customer.CASH_NAME):
        balance = balances.get(c.pk, 0)
        data.append({
            "id": c.pk,
            "name": c.name,
            "phone": c.phone,
            "is_walkin_book": c.is_walkin_book,
            "balance": str(balance),
            "credit_limit": str(c.credit_limit),
            "over_limit": c.credit_limit > 0 and balance > c.credit_limit,
        })
    return JsonResponse({"ok": True, "customers": data})


def _client_time(raw):
    """Time the entry was made on the phone; ignored if missing, future or older than 30 days."""
    now = timezone.now()
    try:
        when = parse_datetime(raw) if raw else None
    except ValueError:
        when = None
    if when is None:
        return now
    if timezone.is_naive(when):
        when = timezone.make_aware(when)
    if when > now + timedelta(minutes=5) or when < now - timedelta(days=30):
        return now
    return when


def _errors(form):
    return [str(e) for errs in form.errors.values() for e in errs]


def _result(obj, duplicate=False, warning=""):
    return {
        "ok": True,
        "id": obj.pk,
        "duplicate": duplicate,
        "customer": obj.customer.name,
        "balance": str(obj.customer.balance),
        "warning": warning,
    }


def _create(request, model, form_class):
    client_id = (request.POST.get("client_id") or "").strip()[:36] or None
    if client_id:
        existing = model.objects.filter(client_id=client_id).select_related("customer").first()
        if existing:
            return JsonResponse(_result(existing, duplicate=True))

    data = request.POST.copy()
    # A cash bill with no customer chosen goes to the shared "Cash Customers" record.
    if model is Bill and not data.get("customer") and data.get("payment_type") == Bill.CASH:
        data["customer"] = str(Customer.cash_customer().pk)

    form = form_class(data, request.FILES)
    if not form.is_valid():
        return JsonResponse({"ok": False, "errors": _errors(form)}, status=400)

    obj = form.save(commit=False)
    obj.created_by = request.user
    obj.client_id = client_id
    obj.date = _client_time(request.POST.get("entered_at"))
    try:
        obj.save()
    except IntegrityError:           # two retries arrived at the same moment
        existing = model.objects.filter(client_id=client_id).select_related("customer").first()
        if existing:
            return JsonResponse(_result(existing, duplicate=True))
        raise

    warning = ""
    if model is Bill and obj.payment_type == Bill.CREDIT:
        warning = obj.customer.credit_warning()
    return JsonResponse(_result(obj, warning=warning), status=201)


@require_POST
@api_login_required
def create_bill(request):
    return _create(request, Bill, BillEntryForm)


@require_POST
@api_login_required
def create_payment(request):
    return _create(request, Payment, PaymentEntryForm)