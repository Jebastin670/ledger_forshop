"""
Fills the database with sample data so you can see the homepage, ledgers
and statements working.

Run:    python manage.py seed_data
Reset:  python manage.py seed_data --reset     (deletes ALL bills, payments, customers first)
"""
from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from ledger.models import Bill, Customer, Expense, Payment


class Command(BaseCommand):
    help = "Create sample customers, bills and payments."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true",
                            help="Delete all existing ledger data before seeding")

    @transaction.atomic
    def handle(self, *args, **options):
        if options["reset"]:
            Expense.objects.all().delete()
            Payment.objects.all().delete()
            Bill.objects.all().delete()
            Customer.objects.all().delete()
            self.stdout.write("Old data deleted.")

        now = timezone.now()
        days_ago = lambda n: now - timedelta(days=n)

        # ---- customers -------------------------------------------------
        cash_cust = Customer.objects.create(
            name="Cash Customers", phone="", is_regular=False)
        walkin_book = Customer.objects.create(
            name="Walk-in Credit Book", is_walkin_book=True)
        ravi = Customer.objects.create(
            name="Ravi Stores", phone="9876500001",
            address="Anna Nagar", is_regular=True,
            credit_limit=Decimal("3000"))
        lakshmi = Customer.objects.create(
            name="Lakshmi Catering", phone="9876500002",
            address="T. Nagar", is_regular=True)
        murugan = Customer.objects.create(
            name="Murugan Tea Stall", phone="9876500003",
            address="Adyar", is_regular=True,
            credit_limit=Decimal("500"))   # balance ends above this: shows the warning

        # ---- bills: (customer, days ago, amount, type, buyer_name, note) --
        bills = [
            # Daily cash sales
            (cash_cust, 0, "350.00", Bill.CASH, "", "Morning sales"),
            (cash_cust, 0, "820.50", Bill.CASH, "", "Afternoon sales"),
            (cash_cust, 1, "1240.00", Bill.CASH, "", ""),
            (cash_cust, 2, "980.00", Bill.CASH, "", ""),

            # Ravi Stores: the 1000 -> paid 700 -> balance 300 example, plus more
            (ravi, 10, "1000.00", Bill.CREDIT, "", "Rice and oil"),
            (ravi, 4, "2500.00", Bill.CREDIT, "", "Monthly groceries"),
            (ravi, 0, "640.00", Bill.CREDIT, "", "Vegetables"),

            # Lakshmi Catering: bulk, fully settled
            (lakshmi, 20, "5400.00", Bill.CREDIT, "", "Event order"),
            (lakshmi, 3, "1800.00", Bill.CREDIT, "", "Plastic cups and plates"),

            # Murugan Tea Stall
            (murugan, 6, "450.00", Bill.CREDIT, "", "Sugar, tea powder"),
            (murugan, 1, "320.00", Bill.CREDIT, "", ""),

            # Shared walk-in book (buyer name required)
            (walkin_book, 5, "275.00", Bill.CREDIT, "Selvi (Gate No. 4)", ""),
            (walkin_book, 2, "560.00", Bill.CREDIT, "Kumar auto driver", ""),
            (walkin_book, 0, "190.00", Bill.CREDIT, "Selvi (Gate No. 4)", ""),
        ]
        for customer, d, amount, ptype, buyer, note in bills:
            Bill.objects.create(
                customer=customer, date=days_ago(d), amount=Decimal(amount),
                payment_type=ptype, buyer_name=buyer, note=note)

        # ---- payments: (customer, days ago, amount, mode, note) ----------
        payments = [
            (ravi, 8, "700.00", "cash", "Part payment"),      # 1000 - 700 = 300
            (ravi, 2, "1000.00", "upi", ""),
            (lakshmi, 15, "5400.00", "bank", "Full settlement"),
            (lakshmi, 1, "500.00", "upi", "Advance part payment"),
            (murugan, 3, "200.00", "cash", ""),
            (walkin_book, 1, "275.00", "cash", "Selvi paid her dues"),
        ]
        for customer, d, amount, mode, note in payments:
            Payment.objects.create(
                customer=customer, date=days_ago(d), amount=Decimal(amount),
                mode=mode, note=note)

        # ---- expenses: (days ago, category, amount, note) ------------
        expenses = [
            (0, "transport", "150.00", "Vegetable market auto"),
            (2, "packaging", "400.00", "Carry bags"),
            (5, "electricity", "1800.00", "EB bill"),
            (7, "wages", "3000.00", "Helper weekly wage"),
            (9, "transport", "220.00", "Goods van"),
        ]
        for d, category, amount, note in expenses:
            Expense.objects.create(
                date=(now - timedelta(days=d)).date(), category=category,
                amount=Decimal(amount), note=note)

        self.stdout.write(self.style.SUCCESS(
            f"Created {Customer.objects.count()} customers, "
            f"{Bill.objects.count()} bills, {Payment.objects.count()} payments."))
        for c in Customer.objects.all():
            self.stdout.write(f"  {c.name:<22} balance: Rs {c.balance}")
