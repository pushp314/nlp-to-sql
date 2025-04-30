"""
WSGI config for nlp_to_sql project.
"""

import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'nlp_to_sql.settings')

application = get_wsgi_application()