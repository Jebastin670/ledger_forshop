"""
ledger/models.py -- digital ledger for a small shop.
No products, no stock: just customers, bills (with optional photo of the
handwritten bill) and payments received.

Setup:  python manage.py startapp ledger   (then add "ledger" to INSTALLED_APPS)
        pip install django pillow
"""
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Sum
from django.utils import timezone


class Customer(models.Model):
    CASH_NAME = "Cash Customers"   # shared record for cash sales with no named customer

    name = models.CharField(max_length=120)
    phone = models.CharField(max_length=15, blank=True)
    address = models.CharField(max_length=200, blank=True)
    is_regular = models.BooleanField(
        default=False, help_text="Regular / bulk buyer with their own ledger")
    is_walkin_book = models.BooleanField(
        default=False,
        help_text="Tick for the ONE shared ledger used for all other credit customers")
    credit_limit = models.DecimalField(
        max_digits=12, decimal_places=2, default=0,
        help_text="Warn when balance goes above this amount. 0 = no limit")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    @classmethod
    def cash_customer(cls):
        """The shared 'Cash Customers' record, created on first use."""
        return cls.objects.filter(name=cls.CASH_NAME).first() or cls.objects.create(name=cls.CASH_NAME)

    @property
    def over_limit(self):
        """True if a limit is set and the balance is above it."""
        return self.credit_limit > 0 and self.balance > self.credit_limit

    def credit_warning(self, new_credit=Decimal("0")):
        """
        Soft warning text if balance (+ a new credit bill) is above the limit,
        otherwise "". Never blocks anything, it only warns.
        """
        if self.credit_limit <= 0:
            return ""
        after = self.balance + Decimal(new_credit)
        if after > self.credit_limit:
            return (f"{self.name} owes Rs {after:,.2f}, above the credit limit "
                    f"of Rs {self.credit_limit:,.2f}.")
        return ""

    @property
    def balance(self):
        """What the customer owes now = credit bills - payments received."""
        billed = self.bills.filter(payment_type=Bill.CREDIT).aggregate(t=Sum("amount"))["t"] or Decimal("0")
        paid = self.payments.aggregate(t=Sum("amount"))["t"] or Decimal("0")
        return billed - paid

    def ledger(self):
        """Dated entries with a running balance (oldest first)."""
        rows = []
        for b in self.bills.filter(payment_type=Bill.CREDIT):
            label = f"Bill #{b.pk}" + (f" - {b.buyer_name}" if b.buyer_name else "")
            rows.append((b.date, label, b.amount, Decimal("0"), b))
        for p in self.payments.all():
            rows.append((p.date, f"Payment ({p.get_mode_display()})", Decimal("0"), p.amount, None))
        rows.sort(key=lambda r: r[0])
        running, out = Decimal("0"), []
        for date, desc, debit, credit, bill in rows:
            running += debit - credit
            out.append({"date": date, "desc": desc, "debit": debit,
                        "credit": credit, "balance": running, "bill": bill})
        return out


def bill_image_path(instance, filename):
    # media/bills/<customer id>/<year-month>/<filename>
    return f"bills/{instance.customer_id}/{timezone.now():%Y-%m}/{filename}"


class Bill(models.Model):
    CASH, CREDIT = "cash", "credit"
    PAYMENT_TYPES = [(CASH, "Cash"), (CREDIT, "Credit")]

    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="bills")
    date = models.DateTimeField(default=timezone.now)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    payment_type = models.CharField(max_length=6, choices=PAYMENT_TYPES, default=CASH)
    # For the shared walk-in ledger: who actually took the goods
    buyer_name = models.CharField(
        max_length=120, blank=True, help_text="Needed for the shared walk-in credit book")
    image = models.ImageField(
        upload_to=bill_image_path, blank=True, null=True,
        help_text="Photo of the handwritten bill")
    note = models.CharField(max_length=200, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="+", editable=False)
    client_id = models.CharField(
        max_length=36, unique=True, null=True, blank=True, editable=False,
        help_text="Random id made on the phone; stops double-saving when an upload is retried")

    class Meta:
        ordering = ["-date"]

    def __str__(self):
        return f"Bill #{self.pk} - {self.customer} - {self.amount}"

    def clean(self):
        if self.amount is not None and self.amount <= 0:
            raise ValidationError("Amount must be greater than zero.")
        if (self.payment_type == self.CREDIT and self.customer_id
                and self.customer.is_walkin_book and not self.buyer_name):
            raise ValidationError("Enter the buyer's name for credit in the walk-in book.")


class Payment(models.Model):
    """Money received from a customer against their credit balance."""
    MODES = [("cash", "Cash"), ("upi", "UPI"), ("bank", "Bank transfer")]

    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="payments")
    date = models.DateTimeField(default=timezone.now)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    mode = models.CharField(max_length=5, choices=MODES, default="cash")
    note = models.CharField(max_length=200, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="+", editable=False)
    client_id = models.CharField(
        max_length=36, unique=True, null=True, blank=True, editable=False,
        help_text="Random id made on the phone; stops double-saving when an upload is retried")

    class Meta:
        ordering = ["-date"]

    def __str__(self):
        return f"Payment {self.amount} from {self.customer}"

    def clean(self):
        if self.amount is not None and self.amount <= 0:
            raise ValidationError("Payment must be greater than zero.")


class Expense(models.Model):
    """Money the shop spends: transport, electricity, wages, etc."""
    CATEGORIES = [
        ("transport", "Transport"),
        ("electricity", "Electricity"),
        ("wages", "Wages"),
        ("rent", "Rent"),
        ("packaging", "Packaging"),
        ("other", "Other"),
    ]

    date = models.DateField(default=timezone.localdate)
    category = models.CharField(max_length=12, choices=CATEGORIES, default="other")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    note = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["-date", "-id"]

    def __str__(self):
        return f"{self.get_category_display()} - {self.amount} ({self.date})"

    def clean(self):
        if self.amount is not None and self.amount <= 0:
            raise ValidationError("Amount must be greater than zero.")