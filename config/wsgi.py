import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
application = get_wsgi_application()

# Read the data files now, so the first visitor does not wait for them.
from fuel.places import gazetteer  # noqa: E402
from fuel.stations import stations  # noqa: E402

gazetteer()
stations()
