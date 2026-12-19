# Generated for IT 120 Final Project (Strategy Pattern provider tracking)

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("sms", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="smsmessage",
            name="provider",
            field=models.CharField(
                choices=[
                    ("sandbox", "Sandbox Simulator"),
                    ("twilio", "Twilio Gateway"),
                ],
                default="twilio",
                max_length=20,
            ),
        ),
    ]
