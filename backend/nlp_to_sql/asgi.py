"""
ASGI config for nlp_to_sql project.
"""

import os

from django.core.asgi import get_asgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'nlp_to_sql.settings')

application = get_asgi_application()