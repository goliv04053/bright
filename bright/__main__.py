import sys

from .migrate import migrate

migrate()   # before anything reads the settings

from .app import main  # noqa: E402

sys.exit(main(sys.argv))
