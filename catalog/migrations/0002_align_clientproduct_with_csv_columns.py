from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('catalog', '0001_initial'),
    ]

    operations = [
        migrations.RenameField(
            model_name='clientproduct',
            old_name='sku',
            new_name='model',
        ),
        migrations.RenameField(
            model_name='clientproduct',
            old_name='manufacturer_pn',
            new_name='upc',
        ),
        migrations.RenameField(
            model_name='clientproduct',
            old_name='title',
            new_name='short_description',
        ),
        migrations.RenameField(
            model_name='clientproduct',
            old_name='brand',
            new_name='manufacturer',
        ),
        migrations.RenameField(
            model_name='clientproduct',
            old_name='category',
            new_name='collection',
        ),
        migrations.AddField(
            model_name='clientproduct',
            name='color',
            field=models.CharField(blank=True, max_length=200),
        ),
        migrations.AddField(
            model_name='clientproduct',
            name='map',
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=10, null=True),
        ),
        migrations.RemoveIndex(
            model_name='clientproduct',
            name='catalog_cli_sku_b1648e_idx',
        ),
        migrations.RemoveIndex(
            model_name='clientproduct',
            name='catalog_cli_manufac_289e83_idx',
        ),
        migrations.AddIndex(
            model_name='clientproduct',
            index=models.Index(fields=['model'], name='catalog_cli_model_6f0a2a_idx'),
        ),
        migrations.AddIndex(
            model_name='clientproduct',
            index=models.Index(fields=['upc'], name='catalog_cli_upc_0d4b8f_idx'),
        ),
    ]
