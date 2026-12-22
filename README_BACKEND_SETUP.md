# QuoteFlow — Django backend setup

This ZIP now includes a Django backend and live quotation CRUD APIs. The previous
`preview_server.py` static preview server has been removed. Run the application
with Django instead.

## 1. Install and run

Open a terminal in the folder containing `manage.py`:

```bash
py -m venv .venv
.venv\\Scripts\\activate
pip install -r requirements.txt
py manage.py migrate
py manage.py runserver
```

Open `http://127.0.0.1:8000/`.

If `py` is unavailable, use `python` in the commands.

## 2. API endpoints

| Method | URL | Purpose |
|---|---|---|
| GET | `/api/quotations/` | List quotations |
| POST | `/api/quotations/` | Create quotation |
| GET | `/api/quotations/<id>/` | Retrieve one |
| PUT / PATCH | `/api/quotations/<id>/` | Update quotation |
| DELETE | `/api/quotations/<id>/` | Delete draft quotation |
| POST | `/api/quotations/<id>/submit/` | Submit draft quotation |

The browser adapter in `../frontend/static/js/api.js` is switched to live mode and sends create,
update, delete and submit operations to Django. Totals are recalculated on the
server; totals supplied by the browser are ignored.

## 3. Calculation rule

For each line:
- Gross = quantity × unit price
- Discount = gross × discount percentage
- Taxable amount = gross − discount
- Tax = taxable amount × tax percentage
- Line total = taxable amount + tax

Quotation totals are the sum of the corresponding line values. Values are rounded
to two decimal places using half-up rounding.

## 4. Important project-team integration note

The backend includes a minimal `Quotation` model so this project runs independently.
If your database teammate already has a `Quotation` model, compare and merge the
fields before merging this backend into the team's shared Django project. Do not
keep two competing Quotation models.

The frontend still has local demo storage for non-quotation workspace data and the
local AI assistant. Quotation create/update/delete/submit are now connected to the
Django API. Login, AI chat, file uploads and server-side PDF export are not included
in this assigned API module.

For local testing, Django's SQLite database is created as `db.sqlite3` after migrate.
