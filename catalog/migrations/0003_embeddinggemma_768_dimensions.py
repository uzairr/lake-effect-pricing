import pgvector.django.vector
from django.db import migrations


def clear_embeddings(apps, schema_editor):
    ClientProduct = apps.get_model('catalog', 'ClientProduct')
    ClientProduct.objects.update(embedding=None)


class Migration(migrations.Migration):

    dependencies = [
        ('catalog', '0002_align_clientproduct_with_csv_columns'),
    ]

    operations = [
        migrations.RunPython(clear_embeddings, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='clientproduct',
            name='embedding',
            field=pgvector.django.vector.VectorField(dimensions=768, null=True),
        ),
    ]
