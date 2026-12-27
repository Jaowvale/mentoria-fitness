"""Regras de validação usadas por mais de um app."""

# O Postgres não guarda o caractere nulo (\x00). Sem esta regra, um texto com ele
# passaria pelo schema e só quebraria no banco, com erro 500.
SEM_CARACTERE_NULO = r"^[^\x00]*$"
