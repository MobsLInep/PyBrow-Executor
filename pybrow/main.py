from pybrow.api.app import create_app
from pybrow.logging import configure_logging

configure_logging()
app = create_app()

