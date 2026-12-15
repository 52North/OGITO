#Config parameters (env) for KoboToolbox QGIS Server plugin

import os

#API KEY
KOBO_API_KEY = os.environ.get("KOBO_API_KEY", "")

#Base URL of Kobo server
KOBO_URL = os.environ.get("KOBO_URL", "")

#timeout for KoboToolbox API requests (seconds)
KOBO_TIMEOUT = float(os.getenv("KOBO_TIMEOUT", 30))

#max returned submission
#known limitation: currently no paging implemented
KOBO_REQUEST_LIMIT = int(
    os.getenv("KOBO_REQUEST_LIMIT", 5000)
)

# Properties to drop from the output besides the "_"-prefixed Kobo metadata.
# Matched by exact raw field path only (e.g. "group/field"), never by leaf name.
# The env var (comma-separated, e.g. "group/field,other/field") is added to
# the defaults, never replaces them - so defaults can't be dropped by accident.
_DEFAULT_HIDDEN_PROPERTIES = [
    "meta/instanceID",
    "meta/deprecatedID",
    "meta/rootUuid",
    "formhub/uuid",
    "deviceid",
]
KOBO_HIDDEN_PROPERTIES = sorted(
    set(_DEFAULT_HIDDEN_PROPERTIES)
    | {p.strip() for p in os.environ.get("KOBO_HIDDEN_PROPERTIES", "").split(",") if p.strip()}
)

# Filesystem path to a copy of assets/configuration/projects.json that is used for the OGITO instance
OGITO_PROJECTS_JSON_PATH = os.environ.get("OGITO_PROJECTS_JSON_PATH", "/etc/ogito/projects.json")

ALLOWED_PARAMS = {"SERVICE", "MAP", "ASSET", "SUBMISSION", "ATTACHMENT", "LANG", "FULL_LABELS"}

LOG_TAG = "KoboToolboxService"