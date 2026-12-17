"""HTTP integration tests against the deployed OGITO QGIS service."""
import base64
import json
import os
import unittest
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

URL = os.getenv("OGITO_TEST_URL", "http://localhost:8380/")
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4//8/AAX+Av4N70a4AAAAAElFTkSuQmCC"
)


def call(operation, method="GET", data=None, headers=None, **params):
    query = urlencode(dict(SERVICE="OGITO", REQUEST=operation, **params))
    req = Request(URL + ("&" if "?" in URL else "?") + query,
                  data=data, headers=headers or {}, method=method)
    try:
        with urlopen(req, timeout=30) as response:
            return response.status, response.headers, response.read()
    except HTTPError as error:
        with error:
            return error.code, error.headers, error.read()


class OgitoServicesTest(unittest.TestCase):
    def test_image_round_trip(self):
        body = (b'--ogito-test\r\nContent-Disposition: form-data; name="image"; '
                b'filename="test.png"\r\nContent-Type: image/png\r\n\r\n'
                + PNG + b'\r\n--ogito-test--\r\n')
        status, _, result = call("Image", "POST", body,
                                 {"Content-Type": "multipart/form-data; boundary=ogito-test"})
        self.assertEqual(status, 201, result)
        filename = json.loads(result)["filename"]
        try:
            status, headers, data = call("Image", FILENAME=filename)
            self.assertEqual(status, 200, data)
            self.assertEqual(headers.get_content_type(), "image/png")
            self.assertEqual(data, PNG)
        finally:
            status, _, result = call("Image", "DELETE", FILENAME=filename)
            self.assertEqual(status, 200, result)
        self.assertEqual(call("Image", FILENAME=filename)[0], 404)

    def test_upload_preflight(self):
        status, headers, body = call("Image", "OPTIONS", headers={
            "Origin": "http://localhost:4200",
            "Access-Control-Request-Method": "POST",
        })
        self.assertIn(status, (200, 204), body)
        self.assertIn(headers.get("Access-Control-Allow-Origin"), ("*", "http://localhost:4200"))
        self.assertIn("POST", headers.get("Access-Control-Allow-Methods", ""))

    def test_invalid_upload(self):
        status, _, body = call("Image", "POST", b"no file", {"Content-Type": "text/plain"})
        self.assertEqual(status, 400, body)

    def test_geocode(self):
        status, _, body = call("Geocode", address="Münster", limit=1, raw="true",
                               bbox="51.5,7.0,52.5,8.0", proximity="51.95,7.5")
        self.assertEqual(status, 200, body)
        results = json.loads(body)["results"]
        self.assertEqual(len(results), 1, body)
        self.assertIn("Münster", results[0]["label"])
        self.assertTrue(51.5 <= results[0]["latitude"] <= 52.5)
        self.assertTrue(7 <= results[0]["longitude"] <= 8)
        self.assertIn("raw", results[0])

    def test_missing_address(self):
        status, _, body = call("Geocode")
        self.assertEqual(status, 400, body)
        self.assertIn("address", json.loads(body)["errors"][0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
