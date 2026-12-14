import re
from . import config

# values end up in KoboToolbox API URL paths - restrict to plain identifier
# characters so no "/", "?", "#" or ".." can alter the upstream request
ASSET_UID_RE = re.compile(r"[A-Za-z0-9]+")
ID_RE = re.compile(r"[A-Za-z0-9_-]+")


class RequestValidationError(Exception):
    """
    Raised by validate_request() when a request should be rejected.
    """

    def __init__(self, status_code, error, message=None):
        super().__init__(error)
        self.status_code = status_code
        self.error = error
        self.message = message


def validate_request(params):
    """Validates an incoming KOBOTOOLBOX request's parameters: rejects any
    parameter outside ALLOWED_PARAMS, and requires `asset` - the only
    parameter this plugin actually needs to operate, since it's used
    directly to call the KoboToolbox API.

    Returns the validated asset_uid on success. Raises
    RequestValidationError(400, ...) if an unexpected parameter is present,
    `asset` is missing, or `asset`/`submission`/`attachment` contain
    characters outside their allowed identifier format.
    """
    unexpected_params = set(params.keys()) - config.ALLOWED_PARAMS
    if unexpected_params:
        raise RequestValidationError(
            400, "Unexpected parameter(s): " + ", ".join(sorted(unexpected_params))
        )

    asset_uid = params.get("ASSET")
    if not asset_uid:
        raise RequestValidationError(400, "Missing mandatory 'asset' parameter.")
    if not ASSET_UID_RE.fullmatch(asset_uid):
        raise RequestValidationError(400, "Invalid 'asset' parameter.")

    for name in ("SUBMISSION", "ATTACHMENT"):
        value = params.get(name)
        if value and not ID_RE.fullmatch(value):
            raise RequestValidationError(400, f"Invalid '{name.lower()}' parameter.")

    return asset_uid
