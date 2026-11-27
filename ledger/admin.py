from django.contrib import admin, messages
from django.utils.html import format_html

from .models import Bill, Customer, Expense, Payment


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ("name", "phone", "is_regular", "is_walkin_book",
                    "credit_limit", "outstanding", "over_limit_flag")
    list_filter = ("is_regular", "is_walkin_book")
    search_fields = ("name", "phone")

    @admin.display(description="Outstanding")
    def outstanding(self, obj):
        return obj.balance

    @admin.display(description="Over limit", boolean=True)
    def over_limit_flag(self, obj):
        return obj.over_limit


@admin.register(Bill)
class BillAdmin(admin.ModelAdmin):
    list_display = ("id", "date", "customer", "amount", "payment_type", "created_by", "thumb")
    list_filter = ("payment_type", "customer")
    search_fields = ("customer__name", "buyer_name", "note")
    date_hierarchy = "date"
    autocomplete_fields = ("customer",)
    readonly_fields = ("created_by", "client_id")

    def save_model(self, request, obj, form, change):
        if not obj.created_by_id:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)
        # Soft credit-limit warning: the bill is saved, the owner is just alerted.
        if obj.payment_type == Bill.CREDIT:
            warning = obj.customer.credit_warning()
            if warning:
                messages.warning(request, warning)

    @admin.display(description="Photo")
    def thumb(self, obj):
        if obj.image:
            return format_html('<a href="{}" target="_blank"><img src="{}" height="40"></a>',
                               obj.image.url, obj.image.url)
        return "-"


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("date", "customer", "amount", "mode", "created_by")
    list_filter = ("mode",)
    autocomplete_fields = ("customer",)
    readonly_fields = ("created_by", "client_id")

    def save_model(self, request, obj, form, change):
        if not obj.created_by_id:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = ("date", "category", "amount", "note")
    list_filter = ("category",)
    date_hierarchy = "date"