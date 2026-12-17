# OGITO services for QGIS Server

From `starter_project/docker`, run `docker compose up --build`. The starter exposes QGIS Server on port 8380 and stores uploaded images in a named volume. The first starter project enables address search.

For a manual install, copy the `ogito` folder into a directory on `QGIS_PLUGINPATH`, install `requirements.txt` in the server's Python environment, and create a directory writable by the QGIS worker. Set `OGITO_IMAGE_DIR` in the worker environment to that directory (default `/var/lib/ogito/images`). Restart the workers. With Apache/mod_fcgid, allow at least 5 MiB plus 64 KiB for multipart framing. The starter's `ogito.conf` also handles cross-origin upload preflight requests.

The worker also accepts the previous upload settings `DESTFOLDER` (alias for the image directory), `SIZELIMIT` (KiB), `EXTENSIONS` (comma-separated subset of supported file extensions), and `FORMFIELD` (default `image`). If increasing the upload limit, update the HTTP server's request limit as well.

Send requests to the same URL as WMS with `SERVICE=OGITO` and one of these operations.

| Request | Parameters | Response |
|---|---|---|
| GET `REQUEST=Ping` | None | Service availability message |
| POST `REQUEST=Image` | Multipart field `image`, PNG/JPEG/GIF/BMP up to 5 MiB | 201 with `filename` and `mimetype` |
| GET `REQUEST=Image` | `FILENAME` returned by upload | Original file and media type |
| DELETE `REQUEST=Image` | `FILENAME` returned by upload | 200 on deletion, 404 for a missing image |
| GET `REQUEST=Geocode` | Required `address`, optional positive `limit` (default 5), `raw=true`, `bbox=minLat,minLon,maxLat,maxLon` and `proximity=lat,lon` | JSON with `query`, `message` and `results` containing label, latitude and longitude |

Geocoding uses Photon and requires outbound network access. Each worker rate-limits provider calls and caches up to 1,000 successful searches.

To test a running starter from the repository root, run `python3 tools/tests/test_qgis_services.py`. The test uploads, retrieves and deletes a temporary image, then looks up Münster through Photon. Set `OGITO_TEST_URL` to test another QGIS Server URL.
