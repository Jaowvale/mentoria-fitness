from django.contrib import admin
from django.urls import path

from config.api import api

admin.site.site_header = "Painel da instrutora"
admin.site.site_title = "Mentoria Fitness"
admin.site.index_title = "Gerenciar alunos, planos e conteúdo"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", api.urls),
]
