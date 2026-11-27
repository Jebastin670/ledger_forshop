# Shop Ledger

A simple digital ledger for a small grocery shop, built with Django.

It replaces paper ledgers that get lost: every bill, credit sale and payment is stored in one place, with a photo of the handwritten bill if you want one. There is **no product list and no stock tracking**, only bills, payments and customers.

> **Status:** this code was written and syntax-checked but not run end-to-end during development. Test it with the sample data before you rely on it for real records, and keep backups from day one.

---

## What it does

**Billing**
- Add a bill in a few taps: customer, amount, cash or credit, optional photo of the handwritten bill, optional note.
- Cash bills count toward daily sales only. Credit bills add to the customer's balance.
- Record payments received, including part payments (credit ₹1,000, paid ₹700, balance ₹300).
- A customer's balance is always calculated (credit bills minus payments), never typed in.

**Customers**
- Regular customers each have their own ledger.
- One shared "walk-in book" holds credit for everyone else; the buyer's name is required on each of those bills.
- Cash sales with no named customer go to a shared "Cash Customers" record.
- Fast search: type 2 letters of a name or phone number.
- Optional credit limit per customer, with a soft warning (it never blocks a sale).

**Statements and reports**
- Printable customer statement with running balance, usable as a PDF (browser Print, then Save as PDF).
- Share on WhatsApp button with a ready message and the customer's balance.
- Bills page with search and filters: date range, customer, cash/credit, paid/unpaid.
- Export to CSV (opens in Excel): bills, payments, expenses, customer balances.
- Expenses: record transport, electricity, wages and so on. The homepage shows "sales minus expenses" for the month. This is **not exact profit**, because the cost of goods you buy is not tracked.

**Login and roles**
- **Owner** = a Django superuser. Sees everything, including totals, expenses, exports and the admin site.
- **Staff** = any other user. Can add bills and payments, find customers and view statements. Cannot see totals, the bills list, expenses, exports or the admin site.
- Every bill and payment records who entered it.

**Works with a weak connection**
- Customer search runs on a copy of the customer list stored on the phone.
- If saving fails (no signal, slow network), the entry is saved on the phone and uploads automatically later.
- Each entry has a random ID, so a retried upload never creates a duplicate.
- Bill photos are shrunk on the phone before upload.

---

## Requirements

- Python 3.10 or newer
- Django
- Pillow (needed for bill photos)

No separate database server is needed (SQLite is used), and it runs offline on your own computer.

---

## Setup from scratch

```bash
# 1. Create and activate a virtual environment
python -m venv venv
venv\Scripts\activate            # Windows
source venv/bin/activate         # Mac / Linux

# 2. Install packages
pip install django pillow

# 3. Create the project and the app
django-admin startproject shop .
python manage.py startapp ledger
```

4. **Copy the project files** into `ledger/` (see the folder layout below). Create the `templates/ledger/` and `static/ledger/` folders yourself, because `startapp` does not make them.

5. **Edit `shop/settings.py` and `shop/urls.py`** as shown in `settings_additions.txt`: add `"ledger"` to `INSTALLED_APPS`, media and static settings, login URLs, and the URL include.

6. **Create the database and your owner account**
```bash
python manage.py makemigrations ledger
python manage.py migrate
python manage.py createsuperuser
```

7. **(Optional) Load sample data** to try everything out:
```bash
python manage.py seed_data
```
Use `python manage.py seed_data --reset` to wipe all ledger data and reload the samples. **Never use `--reset` once you have real data.**

8. **Run it**
```bash
python manage.py runserver
```
Open http://127.0.0.1:8000/ and log in.

---

## Folder layout

```
shop_project/
├── manage.py
├── db.sqlite3                    <- your ledger data (back this up)
├── media/                        <- bill photos (back this up)
├── shop/
│   ├── settings.py
│   └── urls.py
└── ledger/
    ├── models.py                 Customer, Bill, Payment, Expense
    ├── admin.py                  admin screens (owner only)
    ├── views.py                  pages
    ├── api.py                    JSON endpoints used by the counter pages
    ├── permissions.py            owner / staff rules
    ├── services.py               balances, paid/unpaid status, bill filtering
    ├── forms.py
    ├── urls.py
    ├── management/commands/
    │   ├── seed_data.py          sample data
    │   └── create_staff_user.py  create a helper login
    ├── templates/ledger/
    │   ├── base.html, login.html
    │   ├── home.html (owner), staff_home.html
    │   ├── new_bill.html, new_payment.html, _queue.html
    │   ├── customers.html, statement.html
    │   ├── bills.html, expenses.html, export.html
    │   └── sw.js                 service worker (offline page cache)
    └── static/ledger/
        ├── css/style.css
        └── js/offline.js, counter.js, customer_search.js
```

---

## Pages

| Address | Who | What |
|---|---|---|
| `/login/` | everyone | Log in |
| `/` | everyone | Owner: today's totals, dues, month summary. Staff: their own entries today |
| `/bill/new/` | everyone | Add a bill (with camera upload) |
| `/payment/new/` | everyone | Receive a payment |
| `/customers/` | everyone | Find a customer |
| `/customers/<id>/statement/` | everyone | Customer statement (print, PDF, WhatsApp) |
| `/bills/` | owner | Search and filter bills |
| `/expenses/` | owner | Add and view expenses |
| `/export/` | owner | Download CSV files |
| `/admin/` | owner | Full data editing |

---

## Users and roles

Create the owner with `createsuperuser` (step 6).

Create a helper (staff) login:
```bash
python manage.py create_staff_user ravi
```
or in the admin: Users, Add user, and leave **Superuser status** unticked.

- Give each helper their own login so you can see who entered what.
- To stop a helper logging in, untick **Active** on their user page. Do not delete the user, because their past entries remember who entered them.
- Reset a password with `python manage.py changepassword ravi`.

---

## How paid and unpaid is decided

Payments are recorded per customer, not per bill. For the "paid / partly paid / unpaid" status on the Bills page, a customer's payments are counted against their **oldest credit bills first**. Cash bills are always paid.

Example: bills of ₹1,000 and ₹2,500 with ₹1,700 paid in total. The ₹1,000 bill is paid, and the ₹2,500 bill is partly paid (₹700 of ₹2,500).

---

## Using it from a phone

1. Run the server so other devices can reach it:
```bash
python manage.py runserver 0.0.0.0:8000
```
2. In `settings.py`, add your computer's local IP address to `ALLOWED_HOSTS`, for example `["192.168.1.10", "localhost", "127.0.0.1"]`.
3. On the phone (same Wi-Fi), open `http://192.168.1.10:8000/`.

**About offline mode**
- If the page is already open when the connection drops, saving always works and uploads later.
- Opening the counter pages with **no connection at all** needs the site to be served over **HTTPS** (for example, hosted online). On plain `http://` over Wi-Fi, browsers do not allow the offline page cache. Saved entries and the customer list still work.
- Balances shown offline are from the last time the phone was online.
- If a helper's login expires while offline, entries wait and upload after they log in again.

---

## Backups

All your data is in two places:

- `db.sqlite3`
- the `media/` folder (bill photos)

Copy both every day, to a pen drive or cloud drive. Everything else can be rebuilt from the code. A backup you have never restored is a guess, so try restoring one onto another computer once.

---

## Before using it for real

- Set `DEBUG = False`, set a new `SECRET_KEY`, and set `ALLOWED_HOSTS` correctly.
- Change the default time zone if you are not in India (`TIME_ZONE` in `settings.py`).
- Set `SHOP_NAME` and `SHOP_PHONE` in `settings.py` so printed statements show your shop's details.
- If you host it online, use HTTPS and serve the `media/` folder with your web server. Django's built-in server is for development only.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `ModuleNotFoundError: No module named 'ledger.urls'` | `ledger/urls.py` is missing or in the wrong folder. It must sit next to `models.py`. |
| CSS not loading | Check `{% load static %}` at the top of `base.html`, that the file is at `ledger/static/ledger/css/style.css`, that `"ledger"` is in `INSTALLED_APPS`, and that `STATIC_URL` is set. Restart the server and hard-refresh (Ctrl+Shift+R). |
| Photo upload error on migrate | Install Pillow: `pip install pillow`. |
| Phone cannot open the site | Use `runserver 0.0.0.0:8000`, add the computer's IP to `ALLOWED_HOSTS`, and allow Python through the firewall. |
| Helper sees "owner only" | That page is owner-only by design. |
| Saved entries stay "waiting to upload" | Check the connection and that the helper is still logged in. Entries upload by themselves once both are fine. |

---

## Ideas for later

- Customer trust level based on payment behaviour (simple, not a credit score)
- Charts: last 7 days, monthly cash vs credit, top customers
- Local language labels for helpers
- Automatic daily backup
- Cancel a bill (void) instead of deleting it, with a change log
- One-click PDF download of statements
