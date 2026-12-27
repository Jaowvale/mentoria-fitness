from django.apps import AppConfig


class MentoriaConfig(AppConfig):
    name = "mentoria"

    def ready(self):
        from mentoria import sinais  # noqa: F401  (importar já liga os sinais)
