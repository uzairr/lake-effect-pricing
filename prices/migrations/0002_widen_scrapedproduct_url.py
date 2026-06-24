from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('prices', '0001_initial'),
    ]

    operations = [
        migrations.AlterField(
            model_name='scrapedproduct',
            name='url',
            field=models.URLField(max_length=2000),
        ),
    ]
