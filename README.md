# ShineLight Church Management System

A web app for running the church: members and leadership, attendance, and finances (tithes,
offerings, special offerings, expenses with approval). Built with Django 5.2 and PostgreSQL 16.

This is **Phase 1 (Foundation)** of the [project plan](https://claude.ai/artifact/1HMzAXppdyiosyW5DLNUdz).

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

## Roles

Created by `python manage.py setup_church`. Give each user one or more roles under **Users and roles**.

| Role | Can do |
| --- | --- |
| Super admin | Everything, including users and settings (create with `createsuperuser`). |
| Head pastor | View everything, approve expenses including the second approval above the limit, see the audit trail. |
| Church administrator | Manage members, groups, leadership and attendance. |
| Treasurer | Record income and expenses, record payments, reverse mistakes, run financial reports. |
| Finance approver | Approve or reject expenses. |
| Welfare officer | Record welfare dues (full welfare module comes in Phase 2). |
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
apps/finance/      funds, accounts, income, expenses, approval rules, reports
templates/         pages (Django templates)
static/            stylesheet (royal blue and gold) and htmx
tests/             automated tests
deploy/            Nginx config and backup script
```

## Next: Phase 2

Welfare dues and claims, projects and pledges, programme budgets, SMS and email (Hubtel or
Arkesel), birthday messages, visitor follow-up workflow and more finance reports.
