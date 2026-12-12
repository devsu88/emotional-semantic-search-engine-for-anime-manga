"""Print the API's OpenAPI schema as JSON: the input of `make types`."""

import json
import sys

from animevibe.api import create_app
from animevibe.config import Settings


def main() -> None:
    app = create_app(Settings(_env_file=None, offline=True))
    json.dump(app.openapi(), sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
