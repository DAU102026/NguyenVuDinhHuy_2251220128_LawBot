"""Thêm lĩnh vực cho văn bản pháp luật và gán cho 29 văn bản đã nạp theo Bảng PL.1 của đề cương.

Văn bản ghi "(liên quan)" trong Bảng PL.1 được xếp vào lĩnh vực chính tương ứng:
Luật Hôn nhân và gia đình, Luật Nuôi con nuôi, Luật Cư trú -> Hộ tịch; Luật Nhà ở, Luật Kinh doanh bất động sản -> Đất đai.
Văn bản không có trong danh sách giữ lĩnh vực trống (được tìm ở mọi phạm vi).
"""
from django.db import migrations, models

CATEGORY_BY_NUMBER = {
    # Hộ tịch
    '60/2014/QH13': 'Hộ tịch',
    '123/2015/NĐ-CP': 'Hộ tịch',
    '04/2020/TT-BTP': 'Hộ tịch',
    '87/2020/NĐ-CP': 'Hộ tịch',
    '281/2016/TT-BTC': 'Hộ tịch',
    '07/2025/NĐ-CP': 'Hộ tịch',
    '120/2025/NĐ-CP': 'Hộ tịch',
    '52/2014/QH13': 'Hộ tịch',
    '52/2010/QH12': 'Hộ tịch',
    '68/2020/QH14': 'Hộ tịch',
    # Đất đai
    '31/2024/QH15': 'Đất đai',
    '43/2024/QH15': 'Đất đai',
    '101/2024/NĐ-CP': 'Đất đai',
    '102/2024/NĐ-CP': 'Đất đai',
    '103/2024/NĐ-CP': 'Đất đai',
    '88/2024/NĐ-CP': 'Đất đai',
    '151/2025/NĐ-CP': 'Đất đai',
    '226/2025/NĐ-CP': 'Đất đai',
    '27/2023/QH15': 'Đất đai',
    '29/2023/QH15': 'Đất đai',
    # Lao động – BHXH
    '45/2019/QH14': 'Lao động',
    '145/2020/NĐ-CP': 'Lao động',
    '70/2023/NĐ-CP': 'Lao động',
    '41/2024/QH15': 'Lao động',
    '158/2025/NĐ-CP': 'Lao động',
    '74/2025/QH15': 'Lao động',
    '293/2025/NĐ-CP': 'Lao động',
    '38/2013/QH13': 'Lao động',
    '74/2024/NĐ-CP': 'Lao động',
}


def assign_categories(apps, schema_editor):
    LegalDocument = apps.get_model('core', 'LegalDocument')
    for number, category in CATEGORY_BY_NUMBER.items():
        LegalDocument.objects.filter(document_number=number).update(category=category)


def clear_categories(apps, schema_editor):
    apps.get_model('core', 'LegalDocument').objects.update(category='')


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0006_legaldocument_bo_luat_type'),
    ]

    operations = [
        migrations.AddField(
            model_name='legaldocument',
            name='category',
            field=models.CharField(
                blank=True, default='', max_length=100, verbose_name='Lĩnh vực',
                choices=[('Hộ tịch', 'Hộ tịch'), ('Đất đai', 'Đất đai'), ('Lao động', 'Lao động – BHXH')],
            ),
        ),
        migrations.RunPython(assign_categories, clear_categories),
    ]
