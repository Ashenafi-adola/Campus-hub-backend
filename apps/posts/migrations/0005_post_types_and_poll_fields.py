import django.contrib.postgres.fields
from django.db import migrations, models


def convert_legacy_post_types(apps, schema_editor):
    Post = apps.get_model("posts", "Post")
    Post.objects.filter(post_type__in=("file", "link")).update(post_type="discussion")


class Migration(migrations.Migration):
    dependencies = [
        ("posts", "0004_post_tags"),
    ]

    operations = [
        migrations.RenameField(
            model_name="post",
            old_name="image",
            new_name="image1",
        ),
        migrations.AddField(
            model_name="post",
            name="image2",
            field=models.ImageField(blank=True, null=True, upload_to="posts/image/"),
        ),
        migrations.AddField(
            model_name="post",
            name="image3",
            field=models.ImageField(blank=True, null=True, upload_to="posts/image/"),
        ),
        migrations.AddField(
            model_name="post",
            name="image4",
            field=models.ImageField(blank=True, null=True, upload_to="posts/image/"),
        ),
        migrations.AddField(
            model_name="post",
            name="polls",
            field=django.contrib.postgres.fields.ArrayField(
                base_field=models.CharField(max_length=255),
                blank=True,
                default=list,
                help_text="List of poll options for poll posts.",
                size=None,
            ),
        ),
        migrations.AddField(
            model_name="post",
            name="poll_votes",
            field=django.contrib.postgres.fields.ArrayField(
                base_field=models.IntegerField(),
                blank=True,
                default=list,
                help_text="List of vote counts corresponding to poll options.",
                size=None,
            ),
        ),
        migrations.AddField(
            model_name="post",
            name="poll_length",
            field=models.DurationField(
                blank=True,
                help_text="Duration for which the poll is active. Only applicable for poll posts.",
                null=True,
            ),
        ),
        migrations.RunPython(
            convert_legacy_post_types,
            migrations.RunPython.noop,
        ),
        migrations.AlterField(
            model_name="post",
            name="post_type",
            field=models.CharField(
                choices=[
                    ("discussion", "Discussion"),
                    ("image", "Image"),
                    ("question", "Question"),
                    ("poll", "Poll"),
                ],
                default="question",
                max_length=20,
            ),
        ),
    ]
