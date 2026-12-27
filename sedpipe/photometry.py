"""Collect the photometry of each galaxy and turn it into a CIGALE input table.

The rules are the ones used in the SDSS paper (run 2):

SDSS (optical, u g r i z)
  * cModel magnitudes, minus the Milky Way extinction SDSS lists for each band.
  * AB corrections u_AB = u - 0.04 and z_AB = z + 0.02.
GALEX (ultraviolet, FUV and NUV), from MAST, GR6/7 catalogue
  * The deepest observation within 3 arcsec that detects the band.
  * Milky Way extinction removed with A_FUV = 8.24 E(B-V) and A_NUV = 8.20 E(B-V) (Wyder et al. 2007).
  * No GALEX data -> the band is left empty and CIGALE ignores it for that galaxy.
WISE (infrared, W1-W4), from IRSA, AllWISE catalogue, within 4 arcsec
  * Vega -> AB offsets +2.699, +3.339, +5.174, +6.620 (Jarrett et al. 2011).
  * Elliptical-aperture magnitudes (w?gmag) when they exist; the standard profile-fit
    magnitudes (w?mpro) miss light from big, nearby galaxies. (For small galaxies the aperture
    value can be the fainter and noisier one, mostly in W3: see the README.)
  * Without gmag, only W3/W4 profile magnitudes are used, with 30% extra error; W1/W2 are dropped.
  * A non-detection becomes an upper limit (CIGALE's convention: negative error).
  * If two WISE sources match (a galaxy split in two), the one brighter in W1 is used.

Every magnitude m becomes a flux in milli-Jansky: F = 10^((8.9 - m)/2.5) * 1000,
with error F * ln(10)/2.5 * (magnitude error).
"""
import math

from . import web

BANDS_SDSS = ["sloan.sdss.u", "sloan.sdss.g", "sloan.sdss.r", "sloan.sdss.i", "sloan.sdss.z"]
BANDS_GALEX = ["galex.FUV", "galex.NUV"]
BANDS_WISE = ["wise.W1", "wise.W2", "wise.W3", "wise.W4"]
ALL_BANDS = BANDS_GALEX + BANDS_SDSS + BANDS_WISE

SDSS_AB = {"u": -0.04, "g": 0.0, "r": 0.0, "i": 0.0, "z": 0.02}
WISE_AB = {1: 2.699, 2: 3.339, 3: 5.174, 4: 6.620}
GALEX_R = {"fuv": 8.24, "nuv": 8.20}
WISE_EXTRA_ERR = 0.30
GALEX_RADIUS = 3.0   # arcsec
WISE_RADIUS = 4.0    # arcsec


def mag_to_mjy(m):
    return 10 ** ((8.9 - m) / 2.5) * 1e3


def flux_err(F, magerr):
    return F * math.log(10) / 2.5 * magerr


def _num(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if (math.isnan(v) or v <= -99) else v


# ---------------------------------------------------------------- SDSS
def fetch_sdss(objids):
    """One SDSS query for all galaxies: position, redshift, ugriz, and the MPA-JHU values."""
    cols = ", ".join(f"p.cModelMag_{b}, p.cModelMagErr_{b}, p.extinction_{b}" for b in "ugriz")
    rows = []
    for i in range(0, len(objids), 200):  # keep each query a sensible size
        chunk = objids[i:i + 200]
        sql = (f"SELECT p.objID, p.ra, p.dec, s.z AS redshift, s.class AS spec_class, s.zWarning AS z_warning, {cols}, "
               "g.lgm_tot_p50, g.sfr_tot_p50 "
               "FROM PhotoObj AS p "
               "LEFT JOIN SpecObj AS s ON s.bestObjID = p.objID "
               "LEFT JOIN galSpecExtra AS g ON g.specObjID = s.specObjID "
               f"WHERE p.objID IN ({', '.join(str(o) for o in chunk)})")
        rows += web.sdss_sql(sql)
    out = {}
    for r in rows:
        oid = r["objID"]
        if oid in out:  # more than one spectrum: keep the first
            continue
        out[oid] = r
    return out


def sdss_fluxes(r):
    row, note = {}, []
    for b, band in zip("ugriz", BANDS_SDSS):
        m, e, ext = _num(r[f"cModelMag_{b}"]), _num(r[f"cModelMagErr_{b}"]), _num(r[f"extinction_{b}"])
        if m is None or e is None:
            row[band] = row[band + "_err"] = float("nan")
            note.append(f"{b}: missing")
            continue
        F = mag_to_mjy(m - (ext or 0.0) + SDSS_AB[b])
        row[band], row[band + "_err"] = F, flux_err(F, e)
    return row, note


# ---------------------------------------------------------------- GALEX
def galex_fluxes(ra, dec):
    row, note = {}, []
    src = [d for d in web.mast_galex(ra, dec, GALEX_RADIUS) if d["distance_arcmin"] * 60 < GALEX_RADIUS]
    for band in ("fuv", "nuv"):
        key = f"galex.{band.upper()}"
        ok = [d for d in src if (d.get(f"{band}_mag") or -1) > 0 and (d.get(f"{band}_magerr") or -1) > 0]
        if not ok:
            row[key] = row[key + "_err"] = float("nan")
            note.append(f"{band.upper()}: none")
            continue
        d = max(ok, key=lambda d: d[f"{band}_exptime"] or 0)
        F = mag_to_mjy(d[f"{band}_mag"] - GALEX_R[band] * d["e_bv"])
        row[key], row[key + "_err"] = F, flux_err(F, d[f"{band}_magerr"])
        note.append(f"{band.upper()}: {d['survey']} {d[f'{band}_exptime']:.0f}s")
    return row, note


# ---------------------------------------------------------------- WISE
def wise_fluxes(ra, dec):
    row, note = {}, []
    ws = [w for w in web.irsa_allwise(ra, dec, WISE_RADIUS) if _num(w["w1mpro"]) is not None]
    if not ws:
        for i in range(1, 5):
            row[f"wise.W{i}"] = row[f"wise.W{i}_err"] = float("nan")
        return row, ["WISE: none"]
    w = min(ws, key=lambda w: _num(w["w1mpro"]))
    has_g = _num(w["w1gmag"]) is not None
    for i in range(1, 5):
        key = f"wise.W{i}"
        g, ge = _num(w[f"w{i}gmag"]), _num(w[f"w{i}gerr"])
        p, pe = _num(w[f"w{i}mpro"]), _num(w[f"w{i}sigmpro"])
        if has_g and g is not None and ge is not None:
            F = mag_to_mjy(g + WISE_AB[i])
            row[key], row[key + "_err"] = F, flux_err(F, ge)
            note.append(f"W{i}: gmag")
        elif i >= 3 and p is not None and pe is not None:
            F = mag_to_mjy(p + WISE_AB[i])
            e = flux_err(F, pe)
            if not has_g:
                e = math.hypot(e, WISE_EXTRA_ERR * F)
            row[key], row[key + "_err"] = F, e
            note.append(f"W{i}: mpro" + ("+30%" if not has_g else ""))
        elif i >= 3 and p is not None:
            F = mag_to_mjy(p + WISE_AB[i])
            row[key], row[key + "_err"] = F, -F / 2  # upper limit
            note.append(f"W{i}: upper limit")
        else:
            row[key] = row[key + "_err"] = float("nan")
            note.append(f"W{i}: dropped")
    return row, note


# ---------------------------------------------------------------- all together
def reject_reason(r):
    """Why this SDSS object can't be fitted, or None if it can.

    The models describe normal galaxies at a known distance, so the spectrum must be classified as a
    galaxy (not a quasar or a star) and its redshift must have no SDSS warning (zWarning = 0)."""
    z = _num(r["redshift"])
    if z is None or z <= 0:
        return "no spectroscopic redshift"
    kind = (r["spec_class"] or "").strip().upper()
    if kind != "GALAXY":
        return f"SDSS classifies its spectrum as {kind or 'unknown'}, not GALAXY"
    if _num(r["z_warning"]) != 0:
        return f"its SDSS redshift is unreliable (zWarning = {r['z_warning']})"
    return None


def build_table(objids, use_uv=True, use_ir=True, log=print):
    """Return (rows, sdss_info). Each row has id, redshift and band fluxes/errors in mJy."""
    log(f"Asking SDSS for {len(objids)} galaxies ...")
    sdss = fetch_sdss(objids)
    rows, info = [], {}
    for n, oid in enumerate(objids, 1):
        r = sdss.get(oid)
        if r is None:
            log(f"  [{n}/{len(objids)}] {oid}: not found in SDSS, skipped")
            continue
        reason = reject_reason(r)
        if reason:
            log(f"  [{n}/{len(objids)}] {oid}: {reason}, skipped")
            continue
        z = _num(r["redshift"])
        ra, dec = float(r["ra"]), float(r["dec"])
        row = {"id": "J" + oid, "redshift": z}
        f, notes = sdss_fluxes(r)
        row.update(f)
        if use_uv:
            f, nt = galex_fluxes(ra, dec); row.update(f); notes += nt
        if use_ir:
            f, nt = wise_fluxes(ra, dec); row.update(f); notes += nt
        rows.append(row)
        info[oid] = {"ra": ra, "dec": dec, "z": z,
                     "mpa_logM": _num(r["lgm_tot_p50"]), "mpa_logSFR": _num(r["sfr_tot_p50"]),
                     "notes": "; ".join(notes)}
        log(f"  [{n}/{len(objids)}] {oid}: z={z:.4f}  " + "; ".join(notes))
    return rows, info


def write_cigale_input(rows, path):
    """Write the space-separated table CIGALE reads. Bands nobody has are left out.
    Returns the list of bands written."""
    bands = [b for b in ALL_BANDS
             if any(b in r and not math.isnan(r[b]) for r in rows)]
    cols = ["id", "redshift"] + [c for b in bands for c in (b, b + "_err")]
    with open(path, "w") as f:
        f.write("# " + " ".join(cols) + "\n")
        for r in rows:
            vals = [r["id"], f"{r['redshift']:.6g}"] + [f"{r.get(c, float('nan')):.6g}" for c in cols[2:]]
            f.write(" ".join(vals) + "\n")
    return bands
