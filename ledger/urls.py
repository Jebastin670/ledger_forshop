from django.contrib.auth import views as auth_views
from django.urls import path

from . import api, views

urlpatterns = [
    # login / logout (Django auth)
    path("login/", auth_views.LoginView.as_view(
        template_name="ledger/login.html", redirect_authenticated_user=True), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),

    path("", views.home, name="home"),

    # counter pages (owner + staff)
    path("bill/new/", views.new_bill, name="new_bill"),
    path("payment/new/", views.new_payment, name="new_payment"),
    path("customers/", views.customers, name="customers"),
    path("customers/search/", views.customer_search, name="customer_search"),
    path("customers/<int:pk>/statement/", views.customer_statement, name="customer_statement"),

    # JSON endpoints used by the counter pages and offline queue
    path("api/customers/", api.customers, name="api_customers"),
    path("api/bills/", api.create_bill, name="api_bills"),
    path("api/payments/", api.create_payment, name="api_payments"),
    path("sw.js", views.service_worker, name="service_worker"),

    # owner only
    path("bills/", views.bills, name="bills"),
    path("expenses/", views.expenses, name="expenses"),
    path("export/", views.export_page, name="export"),
    path("export/bills.csv", views.export_bills, name="export_bills"),
    path("export/payments.csv", views.export_payments, name="export_payments"),
    path("export/expenses.csv", views.export_expenses, name="export_expenses"),
    path("export/customers.csv", views.export_customers, name="export_customers"),
]