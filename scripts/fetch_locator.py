"""Download generalized county (parish) outlines for the locator inset.

Run once; the result is committed under land_change_pipeline/assets/ so the
pipeline itself never depends on this service. Source: U.S. Census Bureau
TIGERweb (public domain). Example:

    python scripts/fetch_locator.py 22 land_change_pipeline/assets/louisiana_parishes.geojson
"""

import ssl
import sys
import urllib.parse
import urllib.request

import certifi  # installed with requests; python.org macOS builds lack system CA certs

URL = "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/State_County/MapServer/1/query"

state_fips, out_path = sys.argv[1], sys.argv[2]
params = {
    "where": f"STATE='{state_fips}'",
    "outFields": "BASENAME,GEOID",
    "returnGeometry": "true",
    "outSR": "4326",
    "maxAllowableOffset": "0.005",  # ~500 m generalization: plenty for a small inset
    "geometryPrecision": "4",
    "f": "geojson",
}
ctx = ssl.create_default_context(cafile=certifi.where())
with urllib.request.urlopen(f"{URL}?{urllib.parse.urlencode(params)}", timeout=60, context=ctx) as resp:
    data = resp.read()
open(out_path, "wb").write(data)
print(f"wrote {len(data):,} bytes to {out_path}")
