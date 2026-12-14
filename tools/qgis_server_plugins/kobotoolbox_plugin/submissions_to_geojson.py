import json
import re
import socket
import urllib.error
import urllib.request
from urllib.parse import quote

# config.py holds every constant/env-var this plugin uses. Relative import
# so this still works when loaded as part of the kobotoolbox_plugin package
# (by kobotoolbox_service.py); falls back to a plain import so this script
# also still runs standalone (`python3 submissions_to_geojson.py`), where a
# relative import would fail with "no known parent package".
try:
    from . import config
    from . import projects_config
except ImportError:
    import config
    import tools.qgis_server_plugins.kobotoolbox_plugin.projects_config as projects_config

headers = {"Authorization": f"Token {config.KOBO_API_KEY}"}

# Matches XLSForm relevant expressions like: selected(${develop},'6')
OTHER_RELEVANT_RE = re.compile(r"selected\(\$\{(\w+)\},\s*'([^']+)'\)")

SUBMISSION_APPROVED_LABEL = "Approved"

def get_label_string(label_val, lang_index=0):
    """Safely extract a label string from Kobo's schemas (handles multi-language dicts/lists).

    Prefers the translation at `lang_index`, falling back to the first non-empty
    translation if that one is missing/blank for this particular item.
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
    """True if `error` is a KoboToolbox request timeout - raised directly
    while reading, or wrapped in a URLError while connecting."""
    if isinstance(error, urllib.error.URLError):
        error = error.reason
    return isinstance(error, (TimeoutError, socket.timeout))

def build_attachment_proxy_url(asset_uid, submission_id, attachment_id, map_value):
    """Builds a same-origin query string back to this QGIS Server service's
    own &SERVICE=KOBOTOOLBOX endpoint for one specific attachment, instead
    of exposing KoboToolbox's own direct download_url. Resolved relative to
    whatever base URL the GeoJSON itself was requested from. See
    fetch_attachment() for the other half of this proxying.

    `map_value` is optional (mirroring &map on this plugin's own requests,
    see request_validation.py) - threaded through from whatever &map the
    original GeoJSON request carried, if any, so generated attachment URLs
    stay authorizable the same way (see tools/project_authz's
    kobotoolbox_authz.py). Omitted from the URL entirely when not given,
    rather than embedding the literal string "None".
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
    """Fetches one attachment's raw bytes directly from KoboToolbox - the
    exact endpoint download_url already points at
    (.../assets/<asset>/data/<submission>/attachments/<attachment>/,
    verified to directly return the binary with its real Content-Type, not
    a redirect) - for the QGIS Server plugin to proxy back to its own
    caller. Returns (content_bytes, content_type).
    """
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
    """Fetches the KoboToolbox form schema and submissions, and builds a
    GeoJSON FeatureCollection dict from them. Does not write anything to
    disk - callers decide what to do with the result (main() below writes it
    to a local OUTPUT_FILE for the CLI use case; the QGIS Server plugin
    instead returns it directly as the HTTP response body).

    `log` receives the same progress messages main() used to print()
    directly - the plugin passes a QGIS logging callback instead, since
    writing to stdout from within a running QGIS Server (FastCGI) process
    would corrupt its response stream.

    `asset_uid` is mandatory - both callers (the service plugin, from the
    request's own `&asset` parameter, and main(), from its own local
    default) always pass it explicitly.

    `proxy_attachments`: if True, attachment fields are same-origin proxy
    URLs back to this QGIS Server service (see build_attachment_proxy_url())
    instead of KoboToolbox's own direct download_url - only meaningful when
    the result is actually served through that service. The CLI's static
    file export (main()) leaves this False, since a relative proxy URL
    would be meaningless once written to a standalone .geojson file with no
    QGIS Server to resolve it against.

    `map_value`: required whenever `proxy_attachments` is True - the
    request's own validated &map value, threaded into each generated
    attachment proxy URL (see build_attachment_proxy_url()) since
    kobotoolbox_service.py requires &map on every request, including those.

    `language`/`use_full_labels`: optional per-request overrides for which
    translation to use and whether to use full question labels as property
    keys at all - the service plugin threads these through from the
    request's own &lang/&full_labels parameters (see kobotoolbox_service.py
    and request_validation.py's ALLOWED_PARAMS); main() leaves them at their
    defaults (first/default language, short technical field names).
    """
    # ==========================================
    # 2. Fetch Form Schema & Build Label Map
    # ==========================================
    # approvedSubmissionsOnly / hiddenProperties resolved up front: raises
    # ProjectsConfigError (fail closed) before any KoboToolbox call if
    # projects.json can't be loaded and no previously loaded copy exists
    approved_only = projects_config.get_approved_submissions_only(asset_uid, log=log)
    layer_hidden_properties = projects_config.get_hidden_properties(asset_uid, log=log)

    asset_path = quote(str(asset_uid), safe='')

    log("Fetching form schema...")
    asset_data = fetch_json(f"{config.KOBO_URL}/api/v2/assets/{asset_path}.json")

    # Resolve which translation index to read labels from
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

    # Build Question to List Map: {question_path: list_name}
    # Build Other-Text Map: {select_question_path: {"other_code": code, "other_field": other_question_path}}
    # Build Question Label Map: {question_path: real, disambiguated question label}
    question_to_list = {}
    other_field_map = {}

    # Labels are free text, not identifiers, so two questions can legitimately share
    # the same wording (e.g. "Kommentar" repeated in several groups). Collect one
    # entry per question first, so colliding labels can be disambiguated afterwards
    # with their enclosing group's label instead of silently overwriting each other.
    # All lookups below are keyed by the question's full data path ($xpath,
    # e.g. "qualify/type") only - never by short name / leaf name, so a field
    # can't pick up another group's label, choice list or "other" text. A
    # data field without an exact match keeps its raw path and raw codes.
    raw_label_entries = []  # (path, label_text, parent_group_label)
    group_stack = []
    schema_paths = set()
    name_to_paths = {}  # short name -> full paths, to resolve ${name} references
    other_candidates = []  # (other_text_path, relevant expression)

    for q in asset_data['content'].get('survey', []):
        q_type = str(q.get('type', ''))
        name = q.get('name')
        label_raw = q.get('label')
        path = q.get('$xpath', name)

        if path:
            schema_paths.add(path)
            if name:
                name_to_paths.setdefault(name, set()).add(path)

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
            # Kobo stores the list name either directly in the type string or in 'select_from_list_name'
            list_name = q.get('select_from_list_name')
            if not list_name and ' ' in q_type:
                list_name = q_type.split(' ', 1)[1]

            if list_name and path:
                question_to_list[path] = list_name

        elif q_type == 'text' and name and name.endswith('_other') and path:
            other_candidates.append((path, q.get('relevant') or ''))

    # Link "Other" free-text fields to the select (by full path) and option code
    # that reveals them, e.g. relevant="${develop} = '3' and selected(${develop},'6')".
    # ${name} is resolved to the select's full path; ambiguous names are skipped.
    for other_path, relevant in other_candidates:
        match = OTHER_RELEVANT_RE.search(relevant)
        if not match:
            continue
        select_name, other_code = match.group(1), match.group(2)
        select_paths = name_to_paths.get(select_name, set())
        if len(select_paths) != 1:
            log(f"Warning: cannot resolve ${{{select_name}}} in relevant of {other_path} to a unique question.")
            continue
        other_field_map[next(iter(select_paths))] = {"other_code": other_code, "other_field": other_path}

    other_field_paths = {info["other_field"] for info in other_field_map.values()}

    # combined once here (not per-row) - checked against the exact RAW field
    # path inside flatten_fields(), before use_full_labels relabeling, so a
    # configured technical field path (e.g. "respondent/age") is still
    # correctly hidden even when the output uses full question labels
    # instead (see resolve_display_key() below). Exact path only, no
    # leaf-name fallback, so "age" never hides an unrelated "other/age".
    hidden_properties = set(config.KOBO_HIDDEN_PROPERTIES) | layer_hidden_properties
    matched_hidden_properties = set()

    def resolve_display_key(key):
        if use_full_labels:
            return question_labels.get(key, key)
        return key

    def flatten_fields(fields, att_map, prefix=""):
        """Flatten one row (or one repeat-group iteration) into GeoJSON properties.

        Repeat groups come back from Kobo as a list of answer-dicts (one per
        repetition) instead of flat columns, so they are recursed into here and
        each iteration is disambiguated with a 1-based counter in its key
        (e.g. "Haushaltsmitglied_1/Alter", "Haushaltsmitglied_2/Alter").
        """
        result = {}

        for key, val in fields.items():
            if key == '_geolocation':
                continue

            # "Other" free-text fields are merged into their select field's label below,
            # so they are not emitted as standalone properties.
            if key in other_field_paths:
                continue

            # dropped before relabeling (see hidden_properties above)
            if key in hidden_properties:
                matched_hidden_properties.add(key)
                continue

            display_key = f"{prefix}{resolve_display_key(key)}"

            # Repeat group: a list of one answer-dict per repetition
            if isinstance(val, list) and val and all(isinstance(item, dict) for item in val):
                for idx, item in enumerate(val, start=1):
                    result.update(flatten_fields(item, att_map, prefix=f"{display_key}_{idx}/"))
                continue

            # 1. Media Field Replacement
            if isinstance(val, str) and val in att_map:
                result[display_key] = att_map[val]
                continue

            # 2. Label Mapping: Replace the raw technical code(s) with the actual label(s)
            list_name = question_to_list.get(key)

            if list_name and val is not None and list_name in label_map:
                val_str = str(val)
                codes = val_str.split(' ') if ' ' in val_str else [val_str]
                other_info = other_field_map.get(key)

                labels = []
                for code in codes:
                    label_text = label_map[list_name].get(code, code)
                    if other_info and code == other_info["other_code"]:
                        other_val = fields.get(other_info["other_field"])
                        if other_val:
                            label_text = f"{label_text}: {other_val}"
                    labels.append(label_text)

                result[display_key] = ', '.join(labels)
            else:
                # Keep the raw value (non-select fields, or codes without a matching list)
                result[display_key] = val

        return result

    # Disambiguate: only touch labels that actually collide across different questions.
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

        # Extremely rare fallback: even the group-qualified label still collides
        # (e.g. two identically-labeled questions in the very same group).
        # Append a counter rather than letting one silently overwrite the other.
        final_label = display_label
        suffix = 2
        while final_label in claimed_labels and claimed_labels[final_label] != primary_id:
            final_label = f"{display_label} ({suffix})"
            suffix += 1
        claimed_labels[final_label] = primary_id

        question_labels[primary_id] = final_label

    # ==========================================
    # 3. Fetch Submissions Data
    # ==========================================
    log("Fetching submissions...")
    data = fetch_json(f"{config.KOBO_URL}/api/v2/assets/{asset_path}/data.json?offset=0&limit={config.KOBO_REQUEST_LIMIT}")
    submissions = data.get('results', [])

    # filter only approved submissions depending on project configuration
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
    # 4. Construct GeoJSON Features
    # ==========================================
    log(f"Processing {len(submissions)} submissions...")
    features = []

    for row in submissions:
        # A. Setup Geometry
        geom = None
        if '_geolocation' in row and isinstance(row['_geolocation'], list) and len(row['_geolocation']) >= 2:
            lat, lon = row['_geolocation'][0], row['_geolocation'][1]
            if lat is not None and lon is not None:
                geom = {
                    "type": "Point",
                    "coordinates": [float(lon), float(lat)]
                }

        # B. Setup Attachment Lookup for this row: either KoboToolbox's own
        # download_url (default), or - if proxy_attachments is set - a
        # same-origin proxy URL back to this QGIS Server service instead
        # (see build_attachment_proxy_url() and the proxy_attachments
        # docstring above).
        submission_id = row.get('_id')
        att_map = {}
        if '_attachments' in row:
            for att in row['_attachments']:
                basename = att.get('filename', '').split('/')[-1]
                if proxy_attachments and submission_id is not None and att.get('id') is not None:
                    att_map[basename] = build_attachment_proxy_url(asset_uid, submission_id, att['id'], map_value)
                elif not proxy_attachments:
                    att_map[basename] = att.get('download_url')

        # C. Build Properties (recurses into repeat groups, see flatten_fields)
        properties = flatten_fields(row, att_map)

        # D. Strip Kobo's internal "_"-prefixed metadata properties, keeping
        # only "_id" and "_submission_time" (renamed to "id" and
        # "submission_time"). Configured hidden properties (hidden_properties
        # above) are already dropped inside flatten_fields(), before
        # relabeling - not repeated here.
        properties = {
            ('id' if k == '_id' else 'submission_time' if k == '_submission_time' else k): v
            for k, v in properties.items()
            if k in ('_id', '_submission_time') or not k.startswith('_')
        }

        # E. Ensure "submission_time" is always the last property
        if 'submission_time' in properties:
            properties['submission_time'] = properties.pop('submission_time')

        # F. Append to Feature List
        features.append({
            "type": "Feature",
            "geometry": geom,
            "properties": properties
        })

    # layer-configured entries only - global defaults like meta/deprecatedID
    # legitimately appear in just some submissions/forms
    unmatched = layer_hidden_properties - matched_hidden_properties - schema_paths
    if unmatched:
        log(f"Warning: hiddenProperties {sorted(unmatched)} match no field path of asset {asset_uid} "
            "(exact raw paths like 'group/field' are required).")

    return {
        "type": "FeatureCollection",
        "features": features
    }


def main():
    """CLI entry point: builds the GeoJSON (see build_geojson()) and writes
    it to OUTPUT_FILE, printing progress straight to the console. KOBO_ASSET_UID/
    OUTPUT_FILE are local here, not in config.py - nothing else needs them.
    """
    KOBO_ASSET_UID = ""  # fill in a real asset uid for local/manual runs
    OUTPUT_FILE = "kobo_submissions.geojson"

    geojson_output = build_geojson(log=print, asset_uid=KOBO_ASSET_UID)

    if not geojson_output["features"]:
        return

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(geojson_output, f, indent=2, ensure_ascii=False)

    print(f"Success! GeoJSON saved to {OUTPUT_FILE}")

if __name__ == "__main__":
    main()
