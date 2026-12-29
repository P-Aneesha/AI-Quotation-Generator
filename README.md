# QuoteFlow AI — Quotation Generator

This project contains a Django 5 backend and a separate frontend built with Django templates, HTML5, CSS3, Bootstrap 5, Bootstrap Icons, and modular vanilla JavaScript.

> Quotation create/read/update/delete/submit operations use the Django API. Other workspace data and authentication remain local browser demos.

## Quick Start

**Windows quick start:** double-click `RUN_WINDOWS.bat`. It creates a virtual environment, installs dependencies, creates `.env` from the example if needed, runs migrations, and starts Django.

Or run manually from the backend folder:

```powershell
cd backend
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
py manage.py migrate
py manage.py runserver
```

For local testing, the project uses SQLite automatically when `DATABASE_URL` is blank. To use the team's Neon PostgreSQL database, set a valid `DATABASE_URL` in `backend/.env`.

Open **http://127.0.0.1:8000/** in your browser. See [backend setup](backend/README_BACKEND_SETUP.md) for API details.

## Public Pages

- `/home/` — public landing page and product overview.
- `/about/` — product approach and principles.
- `/contact/` — getting-started links and a note that a contact channel must be configured before publishing.

The public pages share a visitor navigation and footer. `/` remains the protected workspace dashboard.

## Authentication Screens

- `/login/` — responsive sign-in page with email/password validation and show/hide password.
- `/register/` — account creation with name, optional company, email, password strength, confirmation and duplicate-email checks.
- Protected workspace routes redirect to sign-in when no local demo session exists. Sign out is available from the profile menu.

**Frontend-only authentication notice:** accounts and password hashes are stored in this browser for demonstration. This is not production authentication and does not protect data across devices. Connect a secure backend authentication system before real use.

## Screens Included

| Route | Screen | Highlights |
| --- | --- | --- |
| `/home/` | **Public Home** | Product introduction and workspace highlights |
| `/about/` | **About** | Product approach and principles |
| `/contact/` | **Contact** | Getting-started links and contact setup note |
| `/login/` | **Login** | Responsive sign-in form and local demo session |
| `/register/` | **Register** | Account creation, validation and password strength feedback |
| `/` | **Dashboard** | KPI cards (Total, Draft, Sent, Accepted), win rate, pipeline bars, recent quotations table with search/filter/actions |
| `/quotations/` | **Quotations Library** | All quotations, table/grid view toggle, sort, currency/status filters, duplicate/status/delete actions |
| `/quotations/create/` | **Create Quotation Form** | Sections A–E, Company Profile prefill, client quick-select, dynamic line items (add/duplicate/remove/drag-reorder), live tax & discount formula |
| `/quotations/templates/` | **Template Selection** | Live previews of six quotation layouts using active quotation data + full A4 zoom modal |
| `/quotations/branding/` | **Logo & Signature Upload** | Drag-and-drop & file browse, MIME/size validation, preview/replace/remove, amber missing-slot warnings |
| `/quotations/preview/` | **Preview & Submission** | Print-ready A4 sheet, template quick-switch, client-side demo PDF (`html2pdf.js` + print fallback), Submit → `SENT` |
| `/quotations/edit/` | **Post-Submission Editing** | Split live-preview editor for reopening and revising any quotation, `Save Changes`, `Export Updated PDF` |
| `/clients/` | **Clients Directory** | Add/edit/delete saved clients and launch prefilled quotations |
| `/company-profile/` | **Company Profile** | Reusable business details, owner profile, currency/tax/validity & default terms |
| `/settings/` | **Settings** | Number prefix, JSON backup export, and demo reset |

## Frontend requirement coverage

The browser UI covers the user-facing items in the supplied project brief:

- Quotation header: editable auto-number, issue and due dates, currency and optional reference.
- Company profile: reusable company details and defaults; company name, address and email are required.
- Client details: client name and address are required; contact person, email and phone are optional.
- Line items: add, remove, duplicate and reorder; description, positive quantity, unit price, discount and tax inputs; live totals.
- Totals: subtotal, discounts, taxable amount, tax and grand total are shown as calculated values.
- Notes and terms: payment terms, delivery timeline, notes, default terms and a reusable local terms library.
- Templates: Classic, Modern, Minimal, Bold, Corporate, and Creative previews.
- Branding: logo/signature upload, preview and missing-file warnings.
- Preview, submit, post-submit edit and PDF/print output.
- Clients directory, company profile, settings, dashboard, search and notifications.
- Login/register and sign-out for the local browser demo.

## Persistent AI Chat Assistant (Local Command Assistant)

Click the **AI Assistant** button in the top navbar or the floating bottom-right pill on any screen. Supported commands edit the active quotation locally and persist the changes in browser storage. Example prompts:
- `Add 10% discount to line 2`
- `Change currency to EUR`
- `Add a new line item`
- `Update the client name to Vertex Global`
- `Change payment terms to 50% upfront, 50% on delivery`
- `Remove line item 2`
- `Switch template to Bold`

**Important:** this downloadable frontend does not call a live AI model. It uses a local command assistant for supported edits. Connect a secured Django endpoint at `POST /api/quotations/{id}/chat/` to enable real model responses.

## Frontend and backend folders

```
frontend/
├── static/             # CSS, JavaScript and other browser assets
└── templates/          # Django HTML templates
backend/
├── quotations/         # Django app and quotation API
├── quoteflow/           # Django project configuration and URLs
├── manage.py
├── requirements.txt
└── db.sqlite3
```

The Django settings load templates and static files from `frontend/`.

## Backend API

See [backend setup](backend/README_BACKEND_SETUP.md) for the available quotation API endpoints. The frontend API adapter is [api.js](frontend/static/js/api.js).

## Important storage and AI notes

- Client records, company profile details, branding images, and chat history are stored in the current browser's `localStorage`. Quotation records are managed by the Django API.
- Use **Settings → Export JSON Backup** regularly to back up local records. Clearing browser site data can remove locally saved quotations.
- The PDF action uses the browser-side `html2pdf.js` library when its CDN is reachable and falls back to the browser print dialog otherwise. Choose **Save as PDF** in the print dialog.
- The AI assistant currently supports local command-based edits. A real LLM requires a backend endpoint and API credentials; never place a Groq/OpenAI secret in frontend JavaScript. Login/register is also a frontend demo only: password hashes and sessions stay in the browser and are not a substitute for secure server-side authentication.
- GST is calculated using each line item's GST / tax percentage after that line's discount.
