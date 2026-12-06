# 🍽️ Nxt-Kitchen RMS — Restaurant Management System

[![Live Demo](https://img.shields.io/badge/Live%20Demo-nxt--kitchen--rms.onrender.com-2ea44f?style=for-the-badge&logo=render)](https://nxt-kitchen-rms.onrender.com)
[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-3.1-000000?style=for-the-badge&logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![PostgreSQL](https://img.shields.io/badge/Neon-PostgreSQL-336791?style=for-the-badge&logo=postgresql&logoColor=white)](https://neon.tech/)
[![Bootstrap](https://img.shields.io/badge/Bootstrap-5.3-7952B3?style=for-the-badge&logo=bootstrap&logoColor=white)](https://getbootstrap.com/)

An end-to-end, multilingual (**English & বাংলা**) restaurant operations platform built with **Flask 3.1**, **SQLAlchemy**, and **Neon PostgreSQL**. Designed to connect table-side QR ordering, floor service, live Kitchen Display Systems (KDS), cashier POS billing with integer-paise GST math, A5 PDF receipt generation, and table sanitization workflows.

🌐 **Live Production App:** [https://nxt-kitchen-rms.onrender.com](https://nxt-kitchen-rms.onrender.com)

---

## ✨ Key Features

### 📱 Guest Table-Side QR Ordering (`/t/<token>`)
* **Signed Table QR Codes:** Cryptographic URL-safe tokens per table with instant revocation (`Rotate QR`) and re-activation (`Open QR`) without regenerating printed stickers.
* **Bilingual Digital Menu:** Seamless **English / বাংলা** language toggle across categories, dish descriptions, variants, and add-ons.
* **Self-Service Cart & Live Order Tracker:** Guests browse, customize items, add special kitchen notes, cancel unconfirmed (`added`) items before kitchen dispatch, and track live dish status.

### 🔐 7-Role Access Control (RBAC) & PIN Security
* **Salted 6-Digit PIN Auth:** Staff sign in via email + PBKDF2-salted 6-digit PIN with automatic 10-minute lockout after 5 consecutive failed attempts.
* **Strict Privilege Separation:**
  * 👑 **Admin (`/admin/`, `/manager/`):** Configure restaurant branding, GST %, service charge %, UPI ID, manage staff/Admin accounts, and inspect immutable audit logs.
  * 📋 **Manager (`/manager/`):** Onboard staff (Waiter, Kitchen, Cashier, Cleaner, Manager), manage bilingual menu & stock availability, rotate/delete table QRs, approve >10% discounts/voids, and view sales reports. *(Admin accounts are strictly protected from Manager PIN resets or dismissal.)*
  * 🛎️ **Waiter (`/waiter/`):** Verify incoming Customer QR Inbox orders, send KOTs to the kitchen, manage the live floor map, mark items served, and route bills to the cashier.
  * 👨‍🍳 **Kitchen KDS (`/kitchen/`):** Live Kitchen Order Ticket (KDS) queue displaying special prep notes and advancing dishes through `sent` → `preparing` → `ready`.
  * 💳 **Cashier POS (`/cashier/`):** Open/close cash register shifts with variance tracking, apply discounts (≤10% standard or >10% with Manager PIN), settle Cash/UPI payments, and print A5 PDF receipts.
  * 🧹 **Cleaner (`/cleaner/`):** Dedicated sanitization checklist to transition `dirty` tables post-payment back to `free`.

### ⚡ Event-Driven Live Sync & Financial Accuracy
* **Zero-Waste State Sync (`/api/live-state`):** Replaces aggressive full-page polling with lightweight state-fingerprint checks and cross-tab broadcasts—connected screens refresh automatically only when a role updates an order, dish, or table status.
* **Integer-Paise Currency Engine:** All subtotals, discounts, GST, and service charges calculate in integer paise (`₹1.00 = 100 paise`) to eliminate floating-point rounding drift.
* **Printable A5 PDF Receipts:** Powered by ReportLab with itemized taxes, payment method, and UPI transaction IDs.

---

## 🏗️ System Architecture & Lifecycle

```text
[ Guest Mobile QR ] ──┐
                      ├──▶ [ Flask 3.1 + Gunicorn (Render) ] ──▶ [ Neon PostgreSQL ]
[ 7 Staff Terminals ] ┘      • CSRF & Session Cookie Security      • 18 Relational Tables
                             • 12 Modular Domain Blueprints        • Immutable Audit Logs
                             • Integer-Paise GST & PDF Engine      • Shift & Payment Ledger
