from django import forms

from .models import Customer, Expense
from .services import STATUS_CHOICES, TYPE_CHOICES

DATE_WIDGET = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


class ExpenseForm(forms.ModelForm):
    class Meta:
        model = Expense
        fields = ["date", "category", "amount", "note"]
        widgets = {
            "date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "amount": forms.NumberInput(attrs={"inputmode": "decimal", "step": "0.01",
                                               "placeholder": "0.00"}),
            "note": forms.TextInput(attrs={"placeholder": "Optional note"}),
        }
from django import forms

from .models import Bill, Customer, Expense, Payment
from .services import STATUS_CHOICES, TYPE_CHOICES

DATE_WIDGET = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


class ExpenseForm(forms.ModelForm):
    class Meta:
        model = Expense
        fields = ["date", "category", "amount", "note"]
        widgets = {
            "date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "amount": forms.NumberInput(attrs={"inputmode": "decimal", "step": "0.01",
                                               "placeholder": "0.00"}),
            "note": forms.TextInput(attrs={"placeholder": "Optional note"}),
        }

    def clean_amount(self):
        amount = self.cleaned_data["amount"]
        if amount <= 0:
            raise forms.ValidationError("Amount must be greater than zero.")
        return amount


class DateRangeForm(forms.Form):
    date_from = forms.DateField(required=False, label="From",
                                widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    date_to = forms.DateField(required=False, label="To",
                              widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))

    def clean(self):
        data = super().clean()
        if data.get("date_from") and data.get("date_to") and data["date_from"] > data["date_to"]:
            raise forms.ValidationError("'From' date must be before 'To' date.")
        return data


class BillFilterForm(DateRangeForm):
    q = forms.CharField(required=False, label="Search",
                        widget=forms.TextInput(attrs={"placeholder": "Name, buyer, note or bill no."}))
    customer = forms.ModelChoiceField(queryset=Customer.objects.all(), required=False,
                                      empty_label="All customers")
    payment_type = forms.ChoiceField(choices=TYPE_CHOICES, required=False, label="Type")
    status = forms.ChoiceField(choices=STATUS_CHOICES, required=False, label="Paid status")
    field_order = ["q", "customer", "date_from", "date_to", "payment_type", "status"]


MAX_IMAGE_BYTES = 10 * 1024 * 1024


class BillEntryForm(forms.ModelForm):
    """Validates a bill sent from the counter page (online or from the offline queue)."""
    class Meta:
        model = Bill
        fields = ["customer", "amount", "payment_type", "buyer_name", "note", "image"]

    def clean_image(self):
        image = self.cleaned_data.get("image")
        if image and image.size > MAX_IMAGE_BYTES:
            raise forms.ValidationError("Photo is too large (maximum 10 MB).")
        return image


class PaymentEntryForm(forms.ModelForm):
    class Meta:
        model = Payment
        fields = ["customer", "amount", "mode", "note"]
    def clean_amount(self):
        amount = self.cleaned_data["amount"]
        if amount <= 0:
            raise forms.ValidationError("Amount must be greater than zero.")
        return amount


class DateRangeForm(forms.Form):
    date_from = forms.DateField(required=False, label="From",
                                widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    date_to = forms.DateField(required=False, label="To",
                              widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))

    def clean(self):
        data = super().clean()
        if data.get("date_from") and data.get("date_to") and data["date_from"] > data["date_to"]:
            raise forms.ValidationError("'From' date must be before 'To' date.")
        return data


class BillFilterForm(DateRangeForm):
    q = forms.CharField(required=False, label="Search",
                        widget=forms.TextInput(attrs={"placeholder": "Name, buyer, note or bill no."}))
    customer = forms.ModelChoiceField(queryset=Customer.objects.all(), required=False,
                                      empty_label="All customers")
    payment_type = forms.ChoiceField(choices=TYPE_CHOICES, required=False, label="Type")
    status = forms.ChoiceField(choices=STATUS_CHOICES, required=False, label="Paid status")
    field_order = ["q", "customer", "date_from", "date_to", "payment_type", "status"]