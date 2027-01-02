"""
Elige la base de datos según la configuración. El resto del sistema importa
«sb» desde aquí y no necesita saber cuál es.

  - Con DATABASE_URL: PostgreSQL directo, en esta PC o en un servidor.
  - Sin DATABASE_URL: Supabase, como siempre.
"""

import os

USA_POSTGRES = bool(os.getenv("DATABASE_URL", "").strip())

if USA_POSTGRES:
    from services.postgres import BasePostgres
    sb = BasePostgres(os.environ["DATABASE_URL"].strip())
else:
    from services.supabase_client import sb          # noqa: F401
