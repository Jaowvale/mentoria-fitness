from django.contrib import admin
from django.contrib.staticfiles.urls import staticfiles_urlpatterns
from django.urls import path

from config.api import api
from contas.admin import EntradaNoPainelForm

admin.site.site_header = "Painel da instrutora"
admin.site.site_title = "Mentoria Fitness"
admin.site.index_title = "Gerenciar alunos, planos e conteúdo"
admin.site.login_form = EntradaNoPainelForm  # com limite de tentativas de senha

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", api.urls),
]

# Só com DEBUG ligado: o uvicorn, diferente do runserver, não serve o CSS do painel.
urlpatterns += staticfiles_urlpatterns()
