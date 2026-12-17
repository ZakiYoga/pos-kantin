from django.db import migrations, models


def walk(value, old_key, new_key, old_kind, new_kind):
    if isinstance(value, list):
        return [walk(v, old_key, new_key, old_kind, new_kind) for v in value]
    if not isinstance(value, dict):
        return value
    result = {}
    for key, v in value.items():
        if key == "kind" and v == old_kind:
            v = new_kind
        result[new_key if key == old_key else key] = walk(v, old_key, new_key, old_kind, new_kind)
    return result


def convert(apps, schema_editor, old_key, new_key, old_kind, new_kind):
    db = schema_editor.connection.alias
    Transaction = apps.get_model("transactions", "Transaction")
    AuditLog = apps.get_model("audit", "AuditLog")
    Transaction.objects.using(db).filter(kind=old_kind).update(kind=new_kind)
    for log in AuditLog.objects.using(db).all().iterator():
        detail = walk(log.detail, old_key, new_key, old_kind, new_kind)
        if detail != log.detail:
            log.detail = detail
            log.save(update_fields=["detail"])


def forward(apps, schema_editor):
    convert(apps, schema_editor, "jatah_dipakai", "allowance_used", "jatah", "allowance")


def backward(apps, schema_editor):
    convert(apps, schema_editor, "allowance_used", "jatah_dipakai", "allowance", "jatah")


class Migration(migrations.Migration):
    dependencies = [
        ("transactions", "0003_transaction_buyer_type"),
        ("audit", "0001_initial"),
    ]

    operations = [
        migrations.RenameField("transaction", "jatah_dipakai", "allowance_used"),
        migrations.RenameField("transactionparticipant", "jatah_dipakai", "allowance_used"),
        migrations.AlterField(
            model_name="transaction",
            name="kind",
            field=models.CharField(
                choices=[("allowance", "Kuota makan"), ("tambahan", "Tambahan"), ("non_karyawan", "Non-karyawan")],
                db_index=True, default="allowance", max_length=20,
            ),
        ),
        migrations.RunPython(forward, backward),
    ]
