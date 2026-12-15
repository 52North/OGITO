# Label Matching

How `build_geojson()` in `submissions_to_geojson.py` turns KoboToolbox submissions into GeoJSON properties: which keys and values get labels, which fields are hidden.

## The form (excerpt)

```
survey ($xpath)                  type                        label (en)
──────────────────────────────── ─────────────────────────── ──────────────────────────────────────────
picture/photo                    image                       "#####Take a picture of the place ..."
place/gps                        geopoint                    "#####<span ...>To record your position ..."
place/accuracy                   calculate                   "GPS_Accuracy"
qualify/type                     select_one type             "This is a place…"
qualify/active                   select_multiple active      "What kind of activity is this place good for?"
qualify/active_other             text                        "Please specify other activity/activities:"
qualify/inactive                 select_multiple inactive    "Why is this place not good for physical activity?"
qualify/inactive_other           text                        "Please specify the other reason(s) why ..."
qualify/place_info               text                        "Is there anything else you would like to share ..."
respondent/age, /gender, /restriction  select_one            "Age", "Gender", "I have physical impairments ..."

choices: type     1="...where I like to be physically active."  2="...where I do not like ..."  3="...could be used ..."
         active   1=walking 2=cycling 3=sports 4=working 5=playing 6=other
         inactive 1=too dangerous 2=too loud 3=no equipment 4=other
translations: ["Deutsch (de)", "English (en)"]
```

## Phase 1: lookup tables from the form schema (once per request)

```
lang="English (en)"  →  lang_index = 1   (missing/unknown lang → index 0 = first language)

label_map            {"type":     {"1": "...where I like to be physically active.", "2": ..., "3": ...},
                      "active":   {"1": "walking", ..., "6": "other"},
                      "inactive": {"1": "too dangerous", ..., "4": "other"}, ...}
   ↳ used for: choice code → choice label ("4" → "other", "1 3 5" → "walking, sports, playing")

question_to_list     {"qualify/type": "type", "qualify/active": "active",
                      "qualify/inactive": "inactive", "respondent/gender": "gender", ...}
   ↳ used for: is a submission field a select, and which label_map list applies

raw_label_entries    [("qualify/type", "This is a place…", "3. Rate the place"),
                      ("qualify/inactive_other", "Please specify the other reason(s) ...", "3. Rate the place"),
                      ("respondent/gender", "Gender", "Information on respondents"), ...]
   ↳ used for: input to question_labels (find duplicate labels, group label as prefix) - not used afterwards

question_labels      {"qualify/type": "This is a place…",
                      "qualify/inactive_other": "Please specify the other reason(s) ...",
                      "respondent/gender": "Gender", ...}
   ↳ used for: property keys when full_labels=true (resolve_display_key; unmatched paths keep their raw key)
     duplicate labels → "Group: Label", still duplicate → "Label (2)"

schema_paths         {"picture/photo", "place/gps", "qualify/type", "respondent/age", ...}
   ↳ used for: warning only - layer hiddenProperties entries matching no field path are logged

hidden_properties    defaults (meta/instanceID, meta/deprecatedID, meta/rootUuid, formhub/uuid, deviceid)
                      + KOBO_HIDDEN_PROPERTIES + layer config (e.g. "respondent/age", "place/accuracy")
   ↳ used for: dropping fields by exact raw path, before relabeling
```

Labels are read at `lang_index`; if a label is empty in that language, the first non-empty translation is used.

## Phase 2: matching each submission field (`flatten_fields`)

```
 submission key/value
        │
 _geolocation? ───────────────── yes ─► skip (becomes the geometry)
        │ no
 key in hidden_properties? ───── yes ─► drop (exact raw path)
        │ no
 display key = question_labels[key]  if full_labels and exact match
             = key                   otherwise
        │
 list of dicts (repeat)? ─────── yes ─► recurse, prefix "<display key>_1/", "_2/", ...
        │ no
 value is an attachment file? ── yes ─► attachment URL (proxy or KoboToolbox)
        │ no
 key in question_to_list? ────── yes ─► split codes on spaces, label_map each, join with ", "
        │ no                            (unknown codes stay raw)
        ▼
 raw value
```

Afterwards, `_`-prefixed metadata is dropped except `_id` and `_submission_time` (renamed to `id` / `submission_time`, the latter moved last).

## Example: submission `_id` 1198

```
raw key                  raw value                     step                        output (full_labels=true / false)
───────────────────────  ────────────────────────────  ──────────────────────────  ─────────────────────────────────────────────
_id                      1198                          kept, renamed               id: 1198
picture/photo            "Walkability 17 ...jpg"       attachment → URL            "#####Take a picture ..." / picture/photo
place/gps                "51.443937 7.338491 0 0"      raw value                   "#####<span ...>To record ..." / place/gps
qualify/type             "2"                           label_map["type"]           "This is a place…" / qualify/type
                                                                                   → "...where I do not like to be physically active."
qualify/inactive         "4"                           label_map["inactive"]       "Why is this place not good ..." / qualify/inactive
                                                                                   → "other"
qualify/inactive_other   "Sehr laut durch ..."         text, raw value             "Please specify the other reason(s) ..." /
                                                                                   qualify/inactive_other → "Sehr laut durch ..."
respondent/restriction   "2"                           label_map → "light"         "I have physical impairments ..." / respondent/restriction
respondent/age           "6"                           hidden (layer config)       (dropped)
meta/instanceID, formhub/uuid                          hidden (defaults)           (dropped)
_validation_status, _uuid, …                           "_" metadata                (dropped)
_submission_time         "2021-11-14T07:56:29"         renamed, moved last         submission_time
```

## Rules

- **Exact path only**: a key gets a label, choice list or hidden rule only if it equals a schema `$xpath` - no leaf-name fallback. Unmatched keys keep raw key and raw codes.
- **`_other` fields are ordinary fields**: own label, own property, hideable separately (e.g. `qualify/inactive_other`).
- **Hiding before relabeling**: `hiddenProperties` always uses raw paths, also with full labels.
- **`lang` is the full translation name**, e.g. `English (en)`.
- **Labels are used verbatim**: Markdown/HTML in labels (here photo, GPS) ends up in property keys.

## Gaps

See [Known limitations](README.md#known-limitations): repeat groups untested; `or_other`, `select_*_from_file`, `rank`/`score` show raw codes; only the current form version is used.
