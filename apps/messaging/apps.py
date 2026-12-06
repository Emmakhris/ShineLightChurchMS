from django.apps import AppConfig


class MessagingConfig(AppConfig):
    name = "apps.messaging"
    label = "messaging"
    verbose_name = "SMS and email"

    def ready(self):
        from . import signals  # noqa: F401
