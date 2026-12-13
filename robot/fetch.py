"""GET a JSON API for a tool. Failures carry words the model can say.

The addresses hold API keys, so they never appear in a failure.
"""

import http.client
import json
import urllib.error
import urllib.parse
import urllib.request

TIMEOUT = 4  # seconds a request; a tool may make two or three


class Failed(Exception):
    pass


def get_json(url: str, params: dict, service: str):
    request = urllib.request.Request(f"{url}?{urllib.parse.urlencode(params)}",
                                     headers={"User-Agent": "robot-app"})
    errors = {401: f"the {service} key was refused",
              429: f"the {service} limit is used up; try again later"}
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise Failed(errors.get(error.code, f"{service} error {error.code}")) from None
    except (OSError, http.client.HTTPException):
        raise Failed("cannot reach the internet") from None
    except ValueError:
        raise Failed(f"the {service} reply could not be read") from None
