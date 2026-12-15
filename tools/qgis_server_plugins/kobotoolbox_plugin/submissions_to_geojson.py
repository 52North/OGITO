import json
import socket
import urllib.error
import urllib.request
from urllib.parse import quote

# relative import inside the plugin package, plain import when run standalone
try:
    from . import config
    from . import projects_config
except ImportError:
    import config
    import projects_config

headers = {"Authorization": f"Token {config.KOBO_API_KEY}"} # KoboToolbox API key, sent with every request

SUBMISSION_APPROVED_LABEL = "Approved" # validation status label of approved submissions

def get_label_string(label_val, lang_index=0):
    """Return a label string from a KoboToolbox label (string, dict or list of translations).

    Uses the translation at `lang_index`, else the first non-empty one.
    """
    if isinstance(label_val, dict):
        values = list(label_val.values())
    elif isinstance(label_val, list):
        values = label_val
    else:
        return str(label_val)

    if not values:
        return ""

    if 0 <= lang_index < len(values) and values[lang_index]:
        return str(values[lang_index])

    for value in values:
        if value:
            return str(value)

    return ""

def fetch_json(url):
    """GET a URL with the configured auth header and parse the JSON body."""
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=config.KOBO_TIMEOUT) as response:
        return json.loads(response.read().decode("utf-8"))

def is_timeout(error):
    """True if `error` is a request timeout (raised directly or wrapped in a URLError)."""
    if isinstance(error, urllib.error.URLError):
        error = error.reason
    return isinstance(error, (TimeoutError, socket.timeout))

def build_attachment_proxy_url(asset_uid, submission_id, attachment_id, map_value):
    """Return the query string of this service's attachment proxy for one attachment
    (used instead of KoboToolbox's download_url).

    `map_value`: optional; added as `&map` (needed by the upstream authorization check).
    """
    url = (
        "?service=KOBOTOOLBOX"
        f"&asset={quote(str(asset_uid), safe='')}"
        f"&submission={quote(str(submission_id), safe='')}"
        f"&attachment={quote(str(attachment_id), safe='')}"
    )
    if map_value is not None:
        url += f"&map={quote(str(map_value), safe='')}"
    return url

def fetch_attachment(asset_uid, submission_id, attachment_id):
    """Fetch one attachment from KoboToolbox; returns (bytes, content type)."""
    url = (
        f"{config.KOBO_URL}/api/v2/assets/{quote(str(asset_uid), safe='')}"
        f"/data/{quote(str(submission_id), safe='')}"
        f"/attachments/{quote(str(attachment_id), safe='')}/"
    )
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=config.KOBO_TIMEOUT) as response:
        content_type = response.headers.get("Content-Type", "application/octet-stream")
        return response.read(), content_type

def build_geojson(log=print, asset_uid=None, proxy_attachments=False, map_value=None, language=None, use_full_labels=False):
    """Fetch the form schema and submissions of an asset and return them as a
    GeoJSON FeatureCollection dict.

    `asset_uid`: KoboToolbox asset id (survey)
    `proxy_attachments`: if True, attachment fields are proxy URLs of this
        service (see build_attachment_proxy_url()), else KoboToolbox download URLs
    `map_value`: optional; added as `&map` to the proxy URLs
    `language`: preferred label language (default: first language)
    `use_full_labels`: if True, property keys are question labels, else field paths

    Raises ProjectsConfigError if projects.json can't be loaded.
    """

    # ==========================================
    # 1. Layer configuration (projects.json)
    # ==========================================
    # resolved before any KoboToolbox request
    approved_only = projects_config.get_approved_submissions_only(asset_uid, log=log)
    layer_hidden_properties = projects_config.get_hidden_properties(asset_uid, log=log)

    # ==========================================
    # 2. Fetch form schema & build label maps
    # ==========================================
    asset_path = quote(str(asset_uid), safe='')

    log("Fetching form schema...")
    asset_data = fetch_json(f"{config.KOBO_URL}/api/v2/assets/{asset_path}.json")

    # translation index of the preferred language; first language as fallback
    translations = asset_data['content'].get('translations') or []
    if language is None:
        lang_index = 0
    elif language in translations:
        lang_index = translations.index(language)
    else:
        log(f"Warning: language '{language}' not found in {translations}. Using the first language instead.")
        lang_index = 0

    # Build Label Map: {list_name: {name: label}}
    label_map = {}
    for choice in asset_data['content'].get('choices', []):
        l_name = choice.get('list_name')
        c_name = choice.get('name')
        c_label = get_label_string(choice.get('label'), lang_index)

        if l_name and c_name is not None:
            label_map.setdefault(l_name, {})[str(c_name)] = c_label

    # question_to_list: {question_path: list_name}
    #     e.g. {"place/type": "place_types"}
    # question_labels:  {question_path: disambiguated label} (built below)
    #     e.g. {"place/type": "Place: Type", "building/type": "Building: Type"}
    #
    # All maps are keyed by the full data path ($xpath), never by leaf name.
    # A submission field is matched only if its key equals a schema path:
    #   schema question $xpath "place/type", list "place_types" (1 = "Park", 2 = "Lake")
    #   submission {"place/type": "1 2", "place/type_other": "Pond"}
    #     -> "Place: Type": "Park, Lake", "Place: Other type": "Pond"   (use_full_labels=True)
    #     -> "place/type": "Park, Lake", "place/type_other": "Pond"     (use_full_labels=False)
    #   submission key "type" or "survey/place/type" (no exact match)
    #     -> kept as is with raw value, e.g. "type": "1 2"
    question_to_list = {}

    raw_label_entries = []  # (path, label_text, parent_group_label)
    group_stack = []
    schema_paths = set()

    for q in asset_data['content'].get('survey', []):
        q_type = str(q.get('type', ''))
        name = q.get('name')
        label_raw = q.get('label')
        path = q.get('$xpath', name)

        if path:
            schema_paths.add(path)

        if q_type in ('end_group', 'end_repeat'):
            if group_stack:
                group_stack.pop()
            continue

        if label_raw and path:
            parent_group_label = group_stack[-1] if group_stack else None
            raw_label_entries.append((path, get_label_string(label_raw, lang_index), parent_group_label))

        if q_type in ('begin_group', 'begin_repeat'):
            group_stack.append(get_label_string(label_raw, lang_index) if label_raw else (name or ''))
            continue

        if q_type.startswith(('select_one', 'select_multiple')):
            # list name is in 'select_from_list_name' or in the type string
            list_name = q.get('select_from_list_name')
            if not list_name and ' ' in q_type:
                list_name = q_type.split(' ', 1)[1]

            if list_name and path:
                question_to_list[path] = list_name

    # global defaults + layer config; matched against the exact raw field path
    # (before relabeling), e.g. "respondent/age"
    hidden_properties = set(config.KOBO_HIDDEN_PROPERTIES) | layer_hidden_properties
    matched_hidden_properties = set()

    def resolve_display_key(key):
        if use_full_labels:
            return question_labels.get(key, key)
        return key

    def flatten_fields(fields, att_map, prefix=""):
        """Flatten one submission (or repeat iteration) into GeoJSON properties.

        Repeat groups (lists of dicts) are flattened recursively with a 1-based
        counter in the key, e.g. "household_1/age", "household_2/age".
        """
        result = {}

        for key, val in fields.items():
            if key == '_geolocation':
                continue

            if key in hidden_properties:
                matched_hidden_properties.add(key)
                continue

            display_key = f"{prefix}{resolve_display_key(key)}"

            # repeat group: one dict per repetition
            if isinstance(val, list) and val and all(isinstance(item, dict) for item in val):
                for idx, item in enumerate(val, start=1):
                    result.update(flatten_fields(item, att_map, prefix=f"{display_key}_{idx}/"))
                continue

            # media field: file name -> attachment URL
            if isinstance(val, str) and val in att_map:
                result[display_key] = att_map[val]
                continue

            # select field: choice code(s) -> label(s)
            list_name = question_to_list.get(key)

            if list_name and val is not None and list_name in label_map:
                val_str = str(val)
                codes = val_str.split(' ') if ' ' in val_str else [val_str]
                result[display_key] = ', '.join(label_map[list_name].get(code, code) for code in codes)
            else:
                result[display_key] = val

        return result

    # duplicate labels are prefixed with their group label, e.g. "Group: Comment"
    label_to_ids = {}
    for primary_id, label_text, _ in raw_label_entries:
        label_to_ids.setdefault(label_text, set()).add(primary_id)

    question_labels = {}
    claimed_labels = {}  # final display label -> primary_id that owns it
    for primary_id, label_text, parent_group_label in raw_label_entries:
        if len(label_to_ids[label_text]) > 1 and parent_group_label:
            display_label = f"{parent_group_label}: {label_text}"
        else:
            display_label = label_text

        # still duplicate (same label in the same group): append a counter
        final_label = display_label
        suffix = 2
        while final_label in claimed_labels and claimed_labels[final_label] != primary_id:
            final_label = f"{display_label} ({suffix})"
            suffix += 1
        claimed_labels[final_label] = primary_id

        question_labels[primary_id] = final_label

    # ==========================================
    # 3. Fetch submissions
    # ==========================================
    log("Fetching submissions...")
    data = fetch_json(f"{config.KOBO_URL}/api/v2/assets/{asset_path}/data.json?offset=0&limit={config.KOBO_REQUEST_LIMIT}")
    submissions = data.get('results', [])

    # applied after the fetch, so KOBO_REQUEST_LIMIT caps the unfiltered count
    if approved_only:
        total = len(submissions)
        submissions = [
            s for s in submissions
            if (s.get('_validation_status') or {}).get('label') == SUBMISSION_APPROVED_LABEL
        ]
        log(f"approvedSubmissionsOnly is set for this layer - kept {len(submissions)} of {total} submissions (status {SUBMISSION_APPROVED_LABEL}).")

    if not submissions:
        log("No submissions found.")
        return {"type": "FeatureCollection", "features": []}

    # ==========================================
    # 4. Build GeoJSON features
    # ==========================================
    log(f"Processing {len(submissions)} submissions...")
    features = []

    for row in submissions:
        # geometry from _geolocation [lat, lon]
        geom = None
        if '_geolocation' in row and isinstance(row['_geolocation'], list) and len(row['_geolocation']) >= 2:
            lat, lon = row['_geolocation'][0], row['_geolocation'][1]
            if lat is not None and lon is not None:
                geom = {
                    "type": "Point",
                    "coordinates": [float(lon), float(lat)]
                }

        # attachment file name -> proxy URL or KoboToolbox download_url
        submission_id = row.get('_id')
        att_map = {}
        if '_attachments' in row:
            for att in row['_attachments']:
                basename = att.get('filename', '').split('/')[-1]
                if proxy_attachments and submission_id is not None and att.get('id') is not None:
                    att_map[basename] = build_attachment_proxy_url(asset_uid, submission_id, att['id'], map_value)
                elif not proxy_attachments:
                    att_map[basename] = att.get('download_url')

        properties = flatten_fields(row, att_map)

        # drop "_"-prefixed metadata except _id / _submission_time (renamed)
        properties = {
            ('id' if k == '_id' else 'submission_time' if k == '_submission_time' else k): v
            for k, v in properties.items()
            if k in ('_id', '_submission_time') or not k.startswith('_')
        }

        # submission_time as last property
        if 'submission_time' in properties:
            properties['submission_time'] = properties.pop('submission_time')

        features.append({
            "type": "Feature",
            "geometry": geom,
            "properties": properties
        })

    # warn for layer entries only; global defaults may legitimately be absent
    unmatched = layer_hidden_properties - matched_hidden_properties - schema_paths
    if unmatched:
        log(f"Warning: hiddenProperties {sorted(unmatched)} match no field path of asset {asset_uid} "
            "(exact raw paths like 'group/field' are required).")

    return {
        "type": "FeatureCollection",
        "features": features
    }


def main():
    """CLI entry point: writes the GeoJSON of KOBO_ASSET_UID to OUTPUT_FILE."""
    KOBO_ASSET_UID = ""  # set an asset uid for local runs
    OUTPUT_FILE = "kobo_submissions.geojson"

    geojson_output = build_geojson(log=print, asset_uid=KOBO_ASSET_UID)

    if not geojson_output["features"]:
        return

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(geojson_output, f, indent=2, ensure_ascii=False)

    print(f"Success! GeoJSON saved to {OUTPUT_FILE}")

if __name__ == "__main__":
    main()
