from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('matching', '0001_initial'),
    ]

    operations = [
        migrations.AlterField(
            model_name='matchpair',
            name='competitor_url',
            field=models.URLField(max_length=2000),
        ),
    ]
