from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0011_income_income_account_name'),
    ]

    operations = [
        migrations.AddField(
            model_name='categoryexpenses',
            name='planned_average',
            field=models.DecimalField(
                blank=True,
                decimal_places=2,
                max_digits=12,
                null=True,
                verbose_name='Среднее план',
            ),
        ),
        migrations.AddField(
            model_name='categoryincome',
            name='planned_average',
            field=models.DecimalField(
                blank=True,
                decimal_places=2,
                max_digits=12,
                null=True,
                verbose_name='Среднее план',
            ),
        ),
    ]
