"""Daily scheduled reminders and database backups."""
import base64
import gzip
import json
import os
import re
import smtplib
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from email.message import EmailMessage
from pathlib import Path
from sqlalchemy import func, select, text
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from flask import current_app
from database import db
from models import DeliveryReminderLog, ScheduledDelivery


def _phone_e164(value):
    value = (value or '').strip().replace(' ', '').replace('-', '').replace('(', '').replace(')', '')
    if value.startswith('0') and len(re.sub(r'\D', '', value)) == 10:
        return '+233' + re.sub(r'\D', '', value)[1:]
    if value.startswith('233'):
        return '+' + value
    if value.startswith('+'):
        return value
    return '+' + re.sub(r'\D', '', value)


def _reminder_message(schedule, stage):
    due_label = 'tomorrow' if stage == 'day_before' else ('today' if stage == 'due_today' else 'overdue')
    crates = f'{schedule.crates:g}'
    address = f' Delivery address: {schedule.delivery_address}.' if schedule.delivery_address else ''
    return (f"Hello {schedule.customer_name}, a reminder from K&G Farms: your delivery of "
            f"{crates} egg crate(s) is due {due_label} ({schedule.next_due:%d %b %Y})."
            f"{address} Please contact us on 0548125064 if you need to make changes.")


def _send_twilio(schedule, stage, channel):
    sid, token = os.environ.get('TWILIO_ACCOUNT_SID'), os.environ.get('TWILIO_AUTH_TOKEN')
    sender = os.environ.get('TWILIO_WHATSAPP_FROM' if channel == 'whatsapp' else 'TWILIO_SMS_FROM')
    if not sid or not token or not sender:
        raise RuntimeError('Twilio credentials and sender are not configured.')
    destination = _phone_e164(schedule.customer_phone)
    if channel == 'whatsapp':
        if not os.environ.get('TWILIO_CONTENT_SID'):
            raise RuntimeError('WhatsApp reminders need an approved Twilio Content template (TWILIO_CONTENT_SID).')
        destination = f'whatsapp:{destination}'
        sender = sender if sender.startswith('whatsapp:') else f'whatsapp:{sender}'
        variables = json.dumps({
            '1': schedule.customer_name,
            '2': f'{schedule.crates:g}',
            '3': schedule.next_due.strftime('%d %b %Y'),
            '4': 'tomorrow' if stage == 'day_before' else ('today' if stage == 'due_today' else 'overdue'),
        })
        payload = {'From': sender, 'To': destination,
                   'ContentSid': os.environ['TWILIO_CONTENT_SID'], 'ContentVariables': variables}
    else:
        payload = {'From': sender, 'To': destination, 'Body': _reminder_message(schedule, stage)}
    encoded = urlencode(payload).encode('utf-8')
    auth = base64.b64encode(f'{sid}:{token}'.encode('utf-8')).decode('ascii')
    req = Request(f'https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json', data=encoded,
                  headers={'Authorization': f'Basic {auth}', 'Content-Type': 'application/x-www-form-urlencoded'},
                  method='POST')
    with urlopen(req, timeout=20) as response:
        if response.status not in (200, 201):
            raise RuntimeError(f'Twilio returned HTTP {response.status}.')
        return 'Message accepted by Twilio.'


def _send_email(schedule, stage):
    host = os.environ.get('SMTP_HOST')
    sender = os.environ.get('SMTP_FROM') or os.environ.get('SMTP_USERNAME')
    if not host or not sender or not schedule.customer_email:
        raise RuntimeError('SMTP settings or the customer email address are missing.')
    msg = EmailMessage()
    msg['Subject'] = f"K&G Farms egg delivery due {'tomorrow' if stage == 'day_before' else ('today' if stage == 'due_today' else 'overdue')}"
    msg['From'], msg['To'] = sender, schedule.customer_email
    msg.set_content(_reminder_message(schedule, stage))
    port = int(os.environ.get('SMTP_PORT', '587'))
    username, password = os.environ.get('SMTP_USERNAME'), os.environ.get('SMTP_PASSWORD')
    if port == 465:
        with smtplib.SMTP_SSL(host, port, timeout=20) as smtp:
            if username: smtp.login(username, password or '')
            smtp.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=20) as smtp:
            smtp.starttls()
            if username: smtp.login(username, password or '')
            smtp.send_message(msg)
    return 'Email accepted by SMTP server.'


def send_delivery_reminders():
    channel = os.environ.get('DELIVERY_REMINDER_CHANNEL', 'in_app').strip().lower()
    if channel == 'in_app':
        return {'sent': 0, 'failed': 0, 'skipped': 0, 'channel': channel}
    if channel not in ('whatsapp', 'sms', 'email'):
        raise RuntimeError('DELIVERY_REMINDER_CHANNEL must be in_app, whatsapp, sms, or email.')

    today = date.today()
    schedules = ScheduledDelivery.query.filter(
        ScheduledDelivery.is_active.is_(True),
        ScheduledDelivery.next_due <= today + timedelta(days=1),
    ).order_by(ScheduledDelivery.next_due.asc()).all()
    result = {'sent': 0, 'failed': 0, 'skipped': 0, 'channel': channel}
    for schedule in schedules:
        stage = 'overdue' if schedule.next_due < today else ('due_today' if schedule.next_due == today else 'day_before')
        log = DeliveryReminderLog.query.filter_by(
            schedule_id=schedule.id, due_date=schedule.next_due, reminder_stage=stage,
        ).first()
        if log and log.status == 'sent':
            result['skipped'] += 1
            continue
        if not log:
            log = DeliveryReminderLog(schedule_id=schedule.id, due_date=schedule.next_due,
                                      reminder_stage=stage, channel=channel, status='failed')
            db.session.add(log)
        log.channel = channel
        try:
            log.detail = (_send_email(schedule, stage) if channel == 'email'
                          else _send_twilio(schedule, stage, channel))
            log.status = 'sent'
            log.sent_at = datetime.utcnow()
            result['sent'] += 1
        except Exception as exc:  # save failure per customer; continue the batch
            log.status = 'failed'
            log.detail = str(exc)[:300]
            result['failed'] += 1
        db.session.commit()
    return result


def backup_database():
    backup_dir = Path(os.environ.get('BACKUP_DIR') or (Path(current_app.instance_path) / 'backups'))
    backup_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.utcnow().strftime('%Y%m%dT%H%M%SZ')
    output = backup_dir / f'kg_farms_{timestamp}.json.gz'
    tables = db.metadata.sorted_tables
    connection = db.engine.connect()
    if db.engine.url.get_backend_name() == 'postgresql':
        connection = connection.execution_options(isolation_level='REPEATABLE READ')
    transaction = connection.begin()
    try:
        table_data = []
        for table in tables:
            records = []
            for row in connection.execute(select(table)).mappings():
                records.append(dict(row))
            table_data.append({'name': table.name, 'schema': table.schema, 'rows': records})
        transaction.commit()
    except Exception:
        transaction.rollback()
        raise
    finally:
        connection.close()
    payload = {
        'format': 'kg-farms-backup-v1',
        'created_at': datetime.utcnow().isoformat(timespec='seconds') + 'Z',
        'database_type': db.engine.url.get_backend_name(),
        'tables': table_data,
    }
    with gzip.open(output, 'wt', encoding='utf-8', compresslevel=6) as handle:
        json.dump(payload, handle, default=_json_default, separators=(',', ':'))

    bucket = os.environ.get('BACKUP_S3_BUCKET')
    if bucket:
        try:
            import boto3
        except ImportError as exc:
            raise RuntimeError('Install boto3 to upload backups to S3.') from exc
        key = f"kg-farms/{datetime.utcnow():%Y/%m/%d}/{output.name}"
        boto3.client('s3', region_name=os.environ.get('AWS_REGION')).upload_file(
            str(output), bucket, key, ExtraArgs={'ServerSideEncryption': 'AES256'})
    retention_days = int(os.environ.get('BACKUP_RETENTION_DAYS', '14'))
    cutoff = datetime.utcnow().timestamp() - retention_days * 86400
    for old_backup in backup_dir.glob('kg_farms_*'):
        if old_backup.is_file() and old_backup != output and old_backup.stat().st_mtime < cutoff:
            old_backup.unlink()
    return output


def _json_default(value):
    if isinstance(value, datetime): return {'__kg_type__': 'datetime', 'value': value.isoformat()}
    if isinstance(value, date): return {'__kg_type__': 'date', 'value': value.isoformat()}
    if isinstance(value, time): return {'__kg_type__': 'time', 'value': value.isoformat()}
    if isinstance(value, Decimal): return {'__kg_type__': 'decimal', 'value': str(value)}
    if isinstance(value, bytes): return {'__kg_type__': 'bytes', 'value': base64.b64encode(value).decode('ascii')}
    raise TypeError(f'Cannot serialize {type(value).__name__} in database backup.')


def _json_object_hook(value):
    kind = value.get('__kg_type__')
    raw = value.get('value')
    if kind == 'datetime': return datetime.fromisoformat(raw)
    if kind == 'date': return date.fromisoformat(raw)
    if kind == 'time': return time.fromisoformat(raw)
    if kind == 'decimal': return Decimal(raw)
    if kind == 'bytes': return base64.b64decode(raw)
    return value


def restore_database(backup_path):
    """Replace application table data from a matching K&G JSON backup."""
    with gzip.open(backup_path, 'rt', encoding='utf-8') as handle:
        payload = json.load(handle, object_hook=_json_object_hook)
    if payload.get('format') != 'kg-farms-backup-v1':
        raise RuntimeError('Unsupported backup format. No database rows were changed.')
    by_name = {table.name: table for table in db.metadata.sorted_tables}
    for entry in payload.get('tables', []):
        if entry.get('name') not in by_name:
            raise RuntimeError(f"Backup contains unknown table {entry.get('name')!r}; no database rows were changed.")
    with db.engine.begin() as connection:
        for table in reversed(db.metadata.sorted_tables):
            connection.execute(table.delete())
        for entry in payload['tables']:
            table = by_name[entry['name']]
            known_columns = {column.name for column in table.columns}
            rows = [{key: value for key, value in row.items() if key in known_columns} for row in entry['rows']]
            if rows:
                connection.execute(table.insert(), rows)
        if db.engine.url.get_backend_name() == 'postgresql':
            for table in db.metadata.sorted_tables:
                for column in table.primary_key.columns:
                    sequence = connection.execute(text(
                        'SELECT pg_get_serial_sequence(:table_name, :column_name)'
                    ), {'table_name': table.name, 'column_name': column.name}).scalar()
                    if sequence:
                        highest = connection.execute(select(func.max(column))).scalar()
                        connection.execute(text(
                            'SELECT setval(CAST(:sequence AS regclass), :value, :called)'
                        ), {'sequence': sequence, 'value': highest or 1, 'called': highest is not None})
