from django.db import migrations


def migrate_status_forward(apps, schema_editor):
    LegalDocument = apps.get_model('core', 'LegalDocument')
    mapping = {
        'Còn hiệu lực': 'active',
        'Hết hiệu lực': 'expired',
        'Hết hiệu lực toàn bộ': 'expired',
        'Hết hiệu lực một phần': 'partially_expired',
        'Sắp hết hiệu lực': 'partially_expired',
    }
    for old_val, new_val in mapping.items():
        LegalDocument.objects.filter(status=old_val).update(status=new_val)


def migrate_status_backward(apps, schema_editor):
    LegalDocument = apps.get_model('core', 'LegalDocument')
    reverse_mapping = {
        'active': 'Còn hiệu lực',
        'expired': 'Hết hiệu lực',
        'partially_expired': 'Hết hiệu lực một phần',
    }
    for new_val, old_val in reverse_mapping.items():
        LegalDocument.objects.filter(status=new_val).update(status=old_val)


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0002_legaldocument_issued_date_and_more'),
    ]

    operations = [
        migrations.RunPython(migrate_status_forward, migrate_status_backward),
    ]
