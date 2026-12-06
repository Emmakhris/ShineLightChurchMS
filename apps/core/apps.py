from django.apps import AppConfig


class CoreConfig(AppConfig):
    name = "apps.core"
    label = "core"
    verbose_name = "Church settings"

    def ready(self):
        from . import audit  # noqa: F401  (connects audit signals)
