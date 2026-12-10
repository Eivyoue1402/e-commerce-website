from django.db import migrations


def create_user_table_if_missing(apps, schema_editor):
    user_model = apps.get_model("main", "User")
    existing_tables = schema_editor.connection.introspection.table_names()
    if user_model._meta.db_table not in existing_tables:
        schema_editor.create_model(user_model)


class Migration(migrations.Migration):
    dependencies = [
        ("admin", "0001_initial"),
        ("main", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(
            create_user_table_if_missing,
            migrations.RunPython.noop,
        ),
    ]
