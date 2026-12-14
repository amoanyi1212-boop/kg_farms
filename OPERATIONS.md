# Daily reminders, egg stock, payments, and backups

## Egg stock commitments

The egg inventory page now separates physical eggs on hand, eggs reserved for active delivery schedules due within 7 days, and eggs free to sell. A scheduled delivery reserves its crate quantity (30 eggs per crate) as it enters that 7-day window. Manual egg sales are checked against free stock. Marking a scheduled delivery complete records the delivery and egg sale together, so stock is deducted and the recurring schedule advances. Pause a schedule when a customer stops ordering.

## Recording payments

Sales now track the amount actually received. The payment status is derived as Paid, Partial, or Unpaid, and the balance is shown in Sales and Reports. Daily-log sales use the daily log's money-received value. For scheduled delivery completion, enter the amount collected on the delivery row. Track these balances under **Deliveries → Delivery history & payment tracking**; on a later day, record collections in the daily log's **Payments on previous customer balances** table. That updates the original sale and delivery balance together. Today's receipts against old debts are kept separate from today's sales revenue.

When recording a new daily-log sale with an amount owed, enter the customer's name or phone so the balance can be followed up. The dashboard flags open sale balances and links directly to today's daily log. Repayments are date-stamped in a separate ledger and are safe to retain when today's daily log is edited.

## Automatic delivery reminders

The app always shows upcoming and overdue schedules on the staff dashboard. For messages outside the website, configure a daily Cron Job to run:

```sh
flask --app app daily-maintenance
```

Run it once per day at **07:00 UTC** (same as Ghana time). The task sends reminders for deliveries due tomorrow, today, or overdue, then creates a database backup. Sent reminders are logged so rerunning the task does not send the same reminder twice.

Set one `DELIVERY_REMINDER_CHANNEL` value:

- `whatsapp`: Set `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_WHATSAPP_FROM`, and `TWILIO_CONTENT_SID`. Twilio requires an approved WhatsApp Content template for business-initiated reminders. Use four template variables in this order: customer name, crate count, due date, and `tomorrow` / `today` / `overdue`. The customer phone may be entered in Ghana local format (`0548125064`) or international format.
- `sms`: Set `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, and `TWILIO_SMS_FROM` to an SMS-capable Twilio sender. Use this only for customers who have agreed to receive SMS.
- `email`: Set `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM`, `SMTP_USERNAME`, and `SMTP_PASSWORD`, and add each customer's email on their schedule. Port 465 uses implicit TLS; other ports use STARTTLS.
- `in_app`: This is the default and sends no external message.

The message includes K&G Farms' contact number, 0548125064. Before enabling a paid messaging channel, confirm the sender and template are approved by the provider. Check task logs for sent and failed counts.

## Automated database backups

`daily-maintenance` creates a compressed, consistent snapshot of all application tables as a timestamped `.json.gz` file. It uses the app's database connection, so the same command works with SQLite and PostgreSQL without requiring `pg_dump`. Local backups are retained for 14 days by default (`BACKUP_RETENTION_DAYS`). Set `BACKUP_DIR` to a persistent disk path if the host's filesystem is temporary.

For an off-site encrypted copy, create a private S3 bucket and set `BACKUP_S3_BUCKET` and `AWS_REGION`. Provide AWS credentials through the host's secret environment settings or an attached IAM role. Uploads use server-side AES-256 encryption. Configure S3 versioning and a lifecycle retention policy in the bucket. Without persistent disk or S3, local backups on an ephemeral host may be lost during a redeploy.

Restore replaces all current application table data. First take a fresh backup, then run this from the project directory with the chosen `.json.gz` file:

```sh
flask --app app restore-database /path/to/kg_farms_backup.json.gz --yes
```

The restore command resets PostgreSQL ID sequences after restoring rows. It checks the backup format and table names before replacing data.

## Deployment checklist

1. Deploy the application code and allow startup to create the additive delivery/reminder tables and add the new sale/payment columns.
2. Add the messaging and backup environment values as secrets in the hosting platform.
3. Create a daily Cron Job using the same repository, branch, Python version, and `DATABASE_URL` as the web service; run `flask --app app daily-maintenance` at 07:00 UTC.
4. For PostgreSQL, give the Cron Job the same `DATABASE_URL` as the web service. Configure a persistent backup disk or S3 before relying on backups.
5. Run `flask --app app daily-maintenance` once manually and review its log output before leaving the schedule enabled.
