from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("posts", "0009_pollvote_is_active"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="post",
            name="slug",
        ),
    ]
