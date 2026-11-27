"""
Roles (Django auth, no extra tables):
  Owner = a superuser account.        Sees everything, including the admin site.
  Staff = any other logged-in user.   Can add bills/payments, find customers, view statements.
          Staff cannot see totals, the bills list, expenses, exports or the admin site.
"""
from functools import wraps

from django.contrib import messages
from django.contrib.auth.views import redirect_to_login
from django.http import JsonResponse
from django.shortcuts import redirect


def is_owner(user):
    return user.is_authenticated and user.is_superuser


def owner_required(view):
    """Page for the owner only. Staff are sent back to the home page."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if not is_owner(request.user):
            messages.error(request, "That page is for the owner only.")
            return redirect("home")
        return view(request, *args, **kwargs)
    return wrapper


def api_login_required(view):
    """Like login_required, but answers with JSON 401 so the offline queue can tell."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({"ok": False, "errors": ["Please log in again."]}, status=401)
        return view(request, *args, **kwargs)
    return wrapper