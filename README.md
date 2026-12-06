# ShineLight Church Management System

A web app for running the church: members and leadership, attendance, and finances (tithes,
offerings, special offerings, expenses with approval). Built with Django 5.2 and PostgreSQL 16.

Phases 1 to 4 of the [project plan](https://claude.ai/artifact/1HMzAXppdyiosyW5DLNUdz) are built.

## What is in Phase 1

| Area | What you can do |
| --- | --- |
| Members | Add members with photo, contacts, household, status, baptism dates and data-protection consent. Search and filter by status, gender, age group (Children, Youth, Adults) and group. Export to Excel. Each member gets an ID such as `SLC-00012`. |
| Groups and leadership | Men's and Women's Fellowship, Youth, Children's Ministry, choir, ushers and any other group. Church-wide and group positions with start and end dates, so leadership history is kept. |
| Attendance | Create a service or meeting, record a headcount (men, women, children, visitors) or tick members present. Visitor register with follow-up status. Weekly attendance report and a list of members absent for several weeks. |
| Income | Record a member's tithe or gift, or a whole service collection in one screen (counted by / verified by). Special occasions (Harvest, Thanksgiving, Pastor's Appreciation...) can be created at any time. Receipts are numbered and never deleted: mistakes are reversed with a reason. |
| Expenses | Payment vouchers with attachments. Up to the approval limit (GH₵ 1,000 by default) a finance approver approves; above it the head pastor must also approve. Nobody can approve their own request. Then the treasurer records payment. |
| Funds and accounts | Funds (General, Tithes, Building, Missions, Welfare, Programmes) and where money is kept (cash box, bank, MoMo), with live balances. |
| Reports | Income and expenditure, fund balances, cash book with running balance, tithe report, member giving statements. All print to PDF; lists export to Excel. |
| Dashboard | Members, last Sunday's attendance, income and spending this month, items awaiting approval, birthdays this week. |
| Security | Roles, an audit trail of every change, 8-hour sessions, secure cookies and HTTPS settings in production. |

## What Phase 2 adds

| Area | What you can do |
| --- | --- |
| Welfare | Enrol members (one by one or all active members). Record dues for one or several months in one receipt. Each member shows months paid, arrears and whether they are in good standing. Claims (bereavement, hospital, childbirth, marriage) need a member within the arrears limit, are approved or rejected by someone other than the requester, and are paid from the Welfare Fund as an expense. Welfare report with arrears. |
| Projects and pledges | Create a project (e.g. church building) and it gets its own restricted fund. Record contributions, take pledges from members or non-members, see paid, balance and overdue pledges, and a progress bar per project. |
| Programmes | Give a programme (convention, harvest, retreat) an income and expense budget. Income and expenses can be linked to it, and its page shows budget against actual and the net result. |
| Messages | Send SMS or email to all members, a group, an age group, welfare members in arrears and more, with a preview first. Optional automatic SMS receipt when giving is recorded, birthday greetings, and pledge reminders. Every message and recipient is logged. |
| Visitor follow-up | Assign a visitor to a team member, set the next contact date, log calls and visits, and convert a visitor into a member in one click. "My follow-ups" and "Due" filters, and a dashboard card. |

New role: **Follow-up team** (works on assigned visitors). The Welfare officer now runs the
whole welfare module; claim approval is given to the Head pastor and Welfare officer.

### SMS and email setup

In `.env` set `SMS_BACKEND` to `arkesel` or `hubtel` (default `console` only prints messages):

```
SMS_BACKEND=arkesel
ARKESEL_API_KEY=your-key
# or
SMS_BACKEND=hubtel
HUBTEL_CLIENT_ID=...
HUBTEL_CLIENT_SECRET=...
```

The sender ID (default `ShineLight`) is set under **Church settings** and must be registered
with your provider. For email set `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`,
`EMAIL_HOST_PASSWORD` and `DEFAULT_FROM_EMAIL`.

### Daily jobs (birthday greetings and roster reminders)

Run once a day, e.g. 7 AM:

- Linux / Docker: `0 7 * * * docker compose exec -T web python manage.py run_daily_jobs`
- Windows: Task Scheduler running `python manage.py run_daily_jobs` in the project folder.

It is safe to run more than once a day; greetings are only sent once.

## What Phase 3 adds

| Area | What you can do |
| --- | --- |
| Member portal (`/me/`) | Members sign in with their member ID and see their own giving (printable yearly statement), welfare standing, pledges and receipts; update their phone, email and address; register for events; send prayer requests. They never see anyone else's records. Staff give access from the member's page; the temporary password can be sent by SMS and must be changed at first sign-in. |
| Online giving (`/give/`) | Tithes, offerings, welfare dues, pledge payments and project contributions by MoMo (MTN, Telecel, AirtelTigo) or card through Hubtel Online Checkout. Visitors can give without an account. A gift becomes a normal receipt only after Hubtel's status check confirms it; anything that can't be confirmed waits under **Online giving** for the treasurer. |
| Budgets | A yearly budget per income type and expense category, started from last year's actual figures, approved by someone other than the person who prepared it, with budget against actual and variance. |
| Transfers | Money moved between the church's own accounts (banking the Sunday cash, MoMo to bank), with numbered transfers and reversal. |
| Bank reconciliation | Tick off the items on a bank or MoMo statement; the page shows the difference live, and any remaining difference must be explained. |
| Calendar and events | Month calendar, weekly repeating events, facility booking with clash checks, registrations with capacity. |
| Pastoral care | Counselling, hospital and home visits with follow-up dates. Confidential records are only readable by pastors, the author and the person assigned, and the audit trail never stores their text. Prayer requests from the portal or office, with "pastors only" requests hidden from the prayer team. |

New role: **Pastoral team**. The Head pastor sees confidential care records and approves budgets.

### Online giving setup (Hubtel)

1. Open a Hubtel business account and ask Hubtel for **Online Checkout** API keys and your POS Sales (merchant) account number.
2. Ask Hubtel to **whitelist your server's public IP** for the transaction status API. Without it, payments can't be
   confirmed automatically and each one waits for the treasurer to confirm it from the Hubtel dashboard.
3. In `.env` set `PAYMENT_BACKEND=hubtel`, `HUBTEL_PAY_API_ID`, `HUBTEL_PAY_API_KEY`, `HUBTEL_MERCHANT_ACCOUNT` and
   `SITE_URL` (the public https address, which Hubtel calls back on `/give/callback/`).
4. Under **Funds and accounts**, tick "Can be given online" on the income types you want on the giving page.

To try it without money, set `PAYMENT_BACKEND=fake` with `DJANGO_DEBUG=True`: a test page stands in for Hubtel.
Online gifts land in the account "Online giving (Hubtel)"; record Hubtel's settlements to the bank as transfers.

## What Phase 4 adds

| Area | What you can do |
| --- | --- |
| Volunteer rosters (`/rosters/`) | Teams (Ushers and Media are set up for you) with positions and how many people each needs. Add weekly services, then **Fill empty places** shares duties fairly, skipping anyone away or already serving. Members confirm or decline in the portal (**Serving**) and add dates they are away. Optional SMS reminder two days before (Church settings). Print or export to Excel. |
| Children's check-in (`/checkin/`) | Open a session, find a family, check the children in together and print a tag for each child plus a parent tag with the same 4-letter code. Children are released only to someone with that code. Allergies show on the desk and the child's tag. Checked-in children are marked present when the session is linked to a service. |
| Church assets (`/assets/`) | Register property with tag numbers (AST-00001), location, custodian, condition, cost, warranty and photo. Value today uses straight-line depreciation per category. Maintenance and repair log linked to payment vouchers, servicing reminders, and an Excel export of the register. |

New roles: **Children's ministry** (check-in desk) and **Facilities and assets**. Group leaders can manage their team's roster.

## Roles

Created by `python manage.py setup_church`. Give each user one or more roles under **Users and roles**.

| Role | Can do |
| --- | --- |
| Super admin | Everything, including users and settings (create with `createsuperuser`). |
| Head pastor | View everything, approve expenses including the second approval above the limit, see the audit trail, approve budgets, read confidential pastoral records. |
| Church administrator | Manage members, groups, leadership and attendance. |
| Treasurer | Record income and expenses, record payments, reverse mistakes, run financial reports. |
| Finance approver | Approve or reject expenses. |
| Welfare officer | Run welfare: enrolment, dues, claims and approval. |
| Follow-up team | Follow up visitors assigned to them. |
| Children's ministry | Run the children's check-in desk and keep children's allergy and pick-up details. |
| Facilities and assets | Keep the asset register and maintenance log. |
| Pastoral team | Record pastoral care and handle prayer requests (not confidential records unless assigned). |
| Group leader | Sees and takes attendance only for the groups they lead. Link their user to their member record. |
| Usher | Create services, record headcounts and visitors. |

Individual giving amounts are only visible to the Head pastor, Treasurer and Finance approver.

## Settings you can change without code

**Administration → Church settings**: church name, logo, currency (GHS / GH₵), age limits for
Children (12 and under) and Youth (13 to 35), the expense approval limit, welfare dues and the
privacy notice shown on the member form.

---

## Running it on Windows for testing

1. Install [Python 3.12+](https://www.python.org/downloads/) (tick "Add to PATH") and
   [PostgreSQL 16](https://www.postgresql.org/download/windows/).
2. In pgAdmin or `psql`, create a database user and database:
   ```sql
   CREATE USER shinelight WITH PASSWORD 'choose-a-password';
   CREATE DATABASE shinelight OWNER shinelight;
   ```
3. Open PowerShell in this folder:
   ```powershell
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   copy .env.example .env      # then edit .env: DB_PASSWORD, and DJANGO_DEBUG=True for testing
   python manage.py migrate
   python manage.py setup_church
   python manage.py createsuperuser
   python manage.py runserver
   ```
4. Open http://127.0.0.1:8000 and sign in.

Run the tests with `python manage.py test tests`.

## Self-hosting for real use (Docker)

On the church's server (Linux recommended, or Windows with Docker Desktop):

1. Install Docker and Docker Compose.
2. Copy `.env.example` to `.env` and set a long random `DJANGO_SECRET_KEY`, a strong `DB_PASSWORD`,
   `DJANGO_DEBUG=False`, and the server's address in `DJANGO_ALLOWED_HOSTS` and
   `DJANGO_CSRF_TRUSTED_ORIGINS` (e.g. `https://chms.shinelight.org`).
3. Start it: `docker compose up -d --build`
4. Create the first admin: `docker compose exec web python manage.py createsuperuser`
5. Put HTTPS in front (for example Caddy, or Certbot with Nginx) before members' data goes in.
   Until then set `DJANGO_SSL_REDIRECT=False` in `.env`.
6. Schedule `deploy/backup.sh` daily and copy the `backups` folder off the server.

## Data protection (Ghana, Act 843)

- The church should register with the [Data Protection Commission](https://dataprotection.org.gh/) as a data controller.
- The member form shows the privacy notice and records consent and SMS opt-in.
- Access is by role; every change is in the audit trail; use HTTPS and keep backups encrypted.
- To answer a member's request to see their data, open their profile, or export it from the admin.

## Project layout

```
config/            settings and URLs
apps/core/         branch, church settings, audit trail, dashboard, setup_church command
apps/accounts/     users and roles
apps/members/      members, households, groups, positions, leadership
apps/attendance/   services, headcounts, attendance, visitors
apps/finance/      funds, accounts, income, expenses, approval rules, budgets, transfers, reconciliation, reports
apps/welfare/      welfare dues and claims
apps/projects/     projects and pledges
apps/messaging/    SMS and email
apps/giving/       online giving through Hubtel
apps/portal/       member portal
apps/events/       calendar, events, facilities
apps/pastoral/     pastoral care and prayer requests
apps/rosters/      volunteer teams and rosters
apps/checkin/      children's check-in
apps/assets/       asset register and maintenance
templates/         pages (Django templates)
static/            stylesheet (royal blue and gold) and htmx
tests/             automated tests
deploy/            Nginx config and backup script
```

## Still to come

Multi-branch head-office view and a REST API for a mobile app (Phase 4, part 2), when the church needs them.
