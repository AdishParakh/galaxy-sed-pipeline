"""Small helpers for talking to the SDSS, MAST (GALEX) and IRSA (WISE) web services.

Everything goes through `get_text()`, which first tries Python's own downloader and, if the
computer's network blocks it (some school or office networks do), falls back to the `curl`
program that comes with macOS and Linux.
"""
import json
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request

SKYSERVER = "https://skyserver.sdss.org/dr18/SkyServerWS/SearchTools/SqlSearch"
MAST = "https://mast.stsci.edu/api/v0/invoke"
IRSA_TAP = "https://irsa.ipac.caltech.edu/TAP/sync"


def get_text(url, params, method="GET", timeout=120, tries=3):
    """Download `url` with the given parameters and return the reply as text."""
    data = urllib.parse.urlencode(params)
    last = None
    for attempt in range(tries):
        try:
            if method == "GET":
                req = urllib.request.Request(url + "?" + data)
            else:
                req = urllib.request.Request(url, data=data.encode())
            req.add_header("User-Agent", "galaxy-sed-pipeline")
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.URLError as e:
            last = e
            # A certificate problem means the network is intercepting HTTPS: try curl instead.
            if "CERTIFICATE" in str(e).upper() and shutil.which("curl"):
                return _curl(url, params, method, timeout)
        except Exception as e:  # timeouts, dropped connections
            last = e
        time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"Could not reach {url}: {last}")


def _curl(url, params, method, timeout):
    cmd = ["curl", "-s", "-S", "-m", str(timeout)]
    if method == "GET":
        cmd.append("-G")
    for k, v in params.items():
        cmd += ["--data-urlencode", f"{k}={v}"]
    cmd.append(url)
    return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout


def sdss_sql(sql):
    """Run an SQL query on SDSS SkyServer (DR18) and return a list of dicts."""
    txt = get_text(SKYSERVER, {"cmd": sql, "format": "csv"})
    lines = [l for l in txt.splitlines() if l.strip() and not l.startswith("#Table")]
    if not lines or "error" in lines[0].lower() or lines[0].startswith("<"):
        raise RuntimeError("SDSS query failed:\n" + txt[:500])
    head = lines[0].split(",")
    return [dict(zip(head, l.split(","))) for l in lines[1:]]


def mast_galex(ra, dec, radius_arcsec):
    """All GALEX GR6/7 catalogue detections within `radius_arcsec` of (ra, dec)."""
    req = {"service": "Mast.Galex.Catalog",
           "params": {"ra": ra, "dec": dec, "radius": radius_arcsec / 3600.0},
           "format": "json", "pagesize": 500, "page": 1}
    txt = get_text(MAST, {"request": json.dumps(req)}, method="POST")
    reply = json.loads(txt)
    if reply.get("status") != "COMPLETE":
        raise RuntimeError("MAST GALEX query failed: " + txt[:300])
    return reply["data"]


ALLWISE_COLS = ("designation,ra,dec,ext_flg,cc_flags,w1mpro,w1sigmpro,w2mpro,w2sigmpro,w3mpro,w3sigmpro,"
                "w4mpro,w4sigmpro,w1gmag,w1gerr,w2gmag,w2gerr,w3gmag,w3gerr,w4gmag,w4gerr,ph_qual")


def irsa_allwise(ra, dec, radius_arcsec):
    """All AllWISE sources within `radius_arcsec` of (ra, dec), as a list of dicts."""
    q = (f"SELECT {ALLWISE_COLS} FROM allwise_p3as_psd WHERE "
         f"CONTAINS(POINT('ICRS',ra,dec),CIRCLE('ICRS',{ra},{dec},{radius_arcsec / 3600.0}))=1")
    txt = get_text(IRSA_TAP, {"QUERY": q, "FORMAT": "csv"}, method="POST")
    lines = [l for l in txt.splitlines() if l.strip()]
    if not lines or not lines[0].startswith("designation"):
        raise RuntimeError("IRSA WISE query failed: " + txt[:300])
    head = lines[0].split(",")
    return [dict(zip(head, l.split(","))) for l in lines[1:]]
