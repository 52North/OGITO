# FastCGI Geocoding API Gateway

This application serves as a lightweight FastCGI geocoding gateway using Python. It provides wrapper around the [geopy](https://geopy.readthedocs.io/en/stable/) library to interface seamlessly with various upstream geocoding providers.

This implementation is primarily made to be used as geocoding backend for the OGITO application ([see here](./../../README.md#geocoder)). 

By default, the public [Photon geocoder](https://photon.komoot.io/) is used as geocoding provider. The application natively supports `Photon`, `GoogleV3`, and `Nominatim` geocoding backends. The Python script can be extended to support any geocoding provider that is supported by the geopy library.


---

## API Reference

### Geocode Endpoint

Executing the fcgi script calls the `geocode()` function

#### Query Parameters

* **`address`**: The core search string representing the physical address or landmark to locate  (mandatory).
* **`limit`**: Optional integer specifying the maximum count of matched geographic locations to return, defaulting to 5
* **`raw`**: Optional boolean string (`true`/`false`) determining if the upstream provider's original JSON payload should be included  in the response
* **`bbox`**: Optional bounding box coordinate restriction array parsed as 4 comma-separated floating-point coordinates (WGS84).
* **`proximity`**: Optional coordinates (WGS84) for proximity bias configurations parsed as 2 comma-separated floating-point numbers.

#### Expected JSON Formats

Example Request:   
`GET /geocode?address=Allwetterzoo,%20M%C3%BCnster&limit=3&raw=true&bbox=51.5,7.0,52.5,8.0&proximity=51.95,7.5`

##### Successful Response (`200 OK`)

```json
{
  "query": "Allwetterzoo, Münster",
  "results": [
    {
      "label": "Allwetterzoo Münster, Sentruper Straße, Sentrup, Münster, North Rhine-Westphalia, 48149, Germany",
      "latitude": 51.9482594,
      "longitude": 7.5859755106
    }
  ],
  "message": "Found 1 result(s)."
}
```

##### Error Response (`400 Bad Request`)

```json
{
  "errors": [
    "Missing mandatory 'address' parameter."
  ]
}
```

## Deployment

### Production

Example for Apache with `mod_fcgid` on Debian/Ubuntu, script folder `/var/www/scripts`:

1. ( Install Apache, FastCGI and Python: `apt install apache2 libapache2-mod-fcgid python3 python3-venv`, then `a2enmod fcgid headers` )
2. Copy `geocoder.fcgi` to `/var/www/scripts/`
3. Create a virtual environment there (if not existing yet) and install the dependencies - none exists by default, and the dependencies (e.g. `flipflop`) are not available as system packages. The venv is shared with other OGITO scripts in this folder (e.g. `tools/project_authz`), so install each script's requirements into it:
   ```
   python3 -m venv /var/www/scripts/venv
   /var/www/scripts/venv/bin/pip install -r <repo>/tools/geopy_geocoder/requirements.txt
   ```
4. The script's first line must point to that environment's Python (default: `#!/var/www/scripts/venv/bin/python3`); make the script executable and readable for the web server user (`chmod +x geocoder.fcgi`, `chown -R www-data: /var/www/scripts`)
5. Add to the Apache vhost and reload Apache:
   ```
   ScriptAlias /geocode /var/www/scripts/geocoder.fcgi
   # geocoding providers can be slow
   FcgidIOTimeout 60

   <Directory "/var/www/scripts">
       Options +ExecCGI
       AddHandler fcgid-script .fcgi
       Require all granted
       # called directly by the OGITO frontend - restrict the origin in production
       Header always set Access-Control-Allow-Origin "https://<ogito host>"
       Header always set Access-Control-Allow-Methods "GET, OPTIONS"
       Header always set Access-Control-Allow-Headers "Authorization, Content-Type"
   </Directory>
   ```

### Local execution

Run the script directly in a terminal (from this folder, with a virtual environment `venv` created here and `requirements.txt` installed):
```
./venv/bin/python geocoder.fcgi
```
In a terminal the script doesn't start a server. It sends one test request and prints the status, the headers and the JSON response. To test another query, change `test_request` in the `__main__` block of `geocoder.fcgi`.

## Provider Configuration
Upstream provider options and request parameters are modifiable inside the initialization section of `geocoder.fcgi`:
 - Photon: Configured by default  and requires no custom authorization tokens to initiate calls if the public demo of Photon should be used
 - GoogleV3: Requires setting a private API credential string (api_key) and manages bounds parameters during execution.
 - Nominatim: Demands setting an explicit descriptive user agent name string to safely authorize client calls and leverages structured viewport filtering flags (viewbox).  

 Make sure that the Terms of Use are met if one of the public demo geocoding providers (like Photon or Nominatim) is used. Otherwise host a dedicated instance of these OpenSource geocoding services.