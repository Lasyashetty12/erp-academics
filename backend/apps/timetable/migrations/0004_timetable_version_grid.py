from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("timetable", "0003_section_timetable"),
    ]

    operations = [
        migrations.AddField(
            model_name="timetableversion",
            name="grid",
            field=models.JSONField(blank=True, default=dict),
        ),
    ]
