"""Turn CIGALE's results.fits into a readable table, and compare with MPA-JHU and GSWLC.

How the numbers are quoted (same rules as the paper):
  * Every value is CIGALE's Bayesian estimate: the mean of the probability distribution (PDF),
    and its standard deviation as the error.
  * SFR is the average over the last 100 Myr (sfh.sfr100Myrs), taken in linear units and then logged.
    If the error is as big as the value itself (the PDF reaches zero), the SFR is not measured:
    it is reported as an upper limit, log10(mean + std), with sfr_is_limit = True.
"""
import csv
import math
from pathlib import Path

import numpy as np
from astropy.table import Table

L_SUN = 3.828e26  # W

COLUMNS = [
    ("objID", "SDSS object ID"),
    ("redshift", "spectroscopic redshift"),
    ("chi2_red", "reduced chi-squared of the best model (about 1 is good; above about 2 is a poor fit)"),
    ("logM", "log10 stellar mass [Msun]"),
    ("logM_err", "error on logM [dex]"),
    ("logSFR", "log10 star formation rate, last 100 Myr [Msun/yr] (upper limit if sfr_is_limit)"),
    ("logSFR_err_lo", "lower error on logSFR [dex] (empty for limits)"),
    ("logSFR_err_hi", "upper error on logSFR [dex] (empty for limits)"),
    ("sfr_is_limit", "True = SFR not measured, logSFR is a 1-sigma upper limit"),
    ("logsSFR", "log10 specific SFR = SFR / mass [1/yr]"),
    ("E_BV_stars", "colour excess E(B-V) of the starlight [mag]"),
    ("E_BV_stars_err", "error on E_BV_stars [mag]"),
    ("A_FUV", "dust attenuation in the far-UV [mag]"),
    ("A_V", "dust attenuation in the V band [mag]"),
    ("age_mass_Gyr", "mass-weighted age of the stars [Gyr]"),
    ("age_mass_Gyr_err", "error on age_mass_Gyr [Gyr]"),
    ("tau_Gyr", "e-folding time of the star-formation history [Gyr]"),
    ("tau_Gyr_err", "error on tau_Gyr [Gyr]"),
    ("logLdust", "log10 luminosity re-emitted by dust [Lsun] (only meaningful with WISE data)"),
    ("metallicity", "stellar metallicity Z (POORLY CONSTRAINED by photometry: treat as a rough guess)"),
    ("metallicity_err", "error on metallicity"),
    ("mpa_logM", "MPA-JHU log10 stellar mass [Msun], from SDSS"),
    ("mpa_logSFR", "MPA-JHU log10 SFR [Msun/yr], from SDSS"),
    ("gswlc_logM", "GSWLC-2 log10 stellar mass [Msun] (if a GSWLC file was given)"),
    ("gswlc_logSFR", "GSWLC-2 log10 SFR [Msun/yr] (if a GSWLC file was given)"),
    ("bands_used", "number of bands with data"),
    ("photometry_notes", "which GALEX/WISE measurements were used"),
]


def _g(r, name):
    v = r[name] if name in r.colnames else np.nan
    return float(v)


def summarise(results_fits, info, gswlc=None):
    tab = Table.read(results_fits)
    rows = []
    for r in tab:
        oid = str(r["id"]).strip()[1:]
        m, me = _g(r, "bayes.stellar.m_star"), _g(r, "bayes.stellar.m_star_err")
        s, se = _g(r, "bayes.sfh.sfr100Myrs"), _g(r, "bayes.sfh.sfr100Myrs_err")
        limit = not (s > 0 and se < s)
        if limit:
            lsfr, lo, hi = math.log10(max(s + se, 1e-10)), None, None  # the floor avoids log10(0)
        else:
            lsfr = math.log10(s)
            lo, hi = lsfr - math.log10(s - se), math.log10(s + se) - lsfr
        ldust = _g(r, "bayes.dust.luminosity")
        inf = info.get(oid, {})
        g = (gswlc or {}).get(oid, {})
        rows.append({
            "objID": oid,
            "redshift": inf.get("z", np.nan),
            "chi2_red": _g(r, "best.reduced_chi_square"),
            "logM": _g(r, "bayes.stellar.m_star_log"),
            "logM_err": _g(r, "bayes.stellar.m_star_log_err"),
            "logSFR": lsfr, "logSFR_err_lo": lo, "logSFR_err_hi": hi, "sfr_is_limit": limit,
            "logsSFR": lsfr - math.log10(m),
            "E_BV_stars": _g(r, "bayes.attenuation.E_BVs"),
            "E_BV_stars_err": _g(r, "bayes.attenuation.E_BVs_err"),
            "A_FUV": _g(r, "bayes.attenuation.galex.FUV"),
            "A_V": _g(r, "bayes.attenuation.generic.bessell.V"),
            "age_mass_Gyr": _g(r, "bayes.stellar.age_m_star") / 1e3,
            "age_mass_Gyr_err": _g(r, "bayes.stellar.age_m_star_err") / 1e3,
            "tau_Gyr": _g(r, "bayes.sfh.tau_main") / 1e3,
            "tau_Gyr_err": _g(r, "bayes.sfh.tau_main_err") / 1e3,
            "logLdust": math.log10(ldust / L_SUN) if ldust > 0 else np.nan,
            "metallicity": _g(r, "bayes.stellar.metallicity"),
            "metallicity_err": _g(r, "bayes.stellar.metallicity_err"),
            "mpa_logM": inf.get("mpa_logM"), "mpa_logSFR": inf.get("mpa_logSFR"),
            "gswlc_logM": g.get("logM"), "gswlc_logSFR": g.get("logSFR"),
            "bands_used": inf.get("nbands"),
            "photometry_notes": inf.get("notes", ""),
        })
    return rows


def _fmt(v):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return ""
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, float):
        return f"{v:.4g}" if abs(v) < 1e-3 and v != 0 else f"{v:.3f}"
    return str(v)


def write_csv(rows, path):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow([c for c, _ in COLUMNS])
        for r in rows:
            w.writerow([_fmt(r[c]) for c, _ in COLUMNS])
    with open(Path(path).with_name("columns_explained.txt"), "w") as f:
        for c, d in COLUMNS:
            f.write(f"{c:18s} {d}\n")


def print_table(rows, log=print):
    log("")
    log(f"{'objID':>20} {'log M*':>13} {'log SFR':>16} {'E(B-V)':>7} {'age/Gyr':>8} {'chi2':>5}")
    for r in rows:
        if r["sfr_is_limit"]:
            sfr = f"< {r['logSFR']:.2f}"
        else:
            sfr = f"{r['logSFR']:.2f} +{r['logSFR_err_hi']:.2f}/-{r['logSFR_err_lo']:.2f}"
        log(f"{r['objID']:>20} {r['logM']:6.2f} ± {r['logM_err']:.2f} {sfr:>16} "
            f"{r['E_BV_stars']:7.3f} {r['age_mass_Gyr']:8.2f} {r['chi2_red']:5.2f}")
    log("")


# ---------------------------------------------------------------- GSWLC
def read_gswlc(path, objids):
    """Pick our galaxies out of a GSWLC-2 file (e.g. GSWLC-X2.dat from salims.pages.iu.edu/gswlc).
    Columns: objID GLXID plate MJD fiberID RA Dec z chi2 logM logM_err logSFR logSFR_err ...
    Missing values are -99."""
    want, out = set(objids), {}
    with open(path) as f:
        for line in f:
            p = line.split()
            if len(p) < 13 or p[0] not in want:
                continue
            lm, ls = float(p[9]), float(p[11])
            out[p[0]] = {"logM": lm if lm > -99 else None, "logSFR": ls if ls > -99 else None}
    return out


# ---------------------------------------------------------------- comparison plot
def comparison_plot(rows, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    refs = [("mpa", "MPA-JHU", "tab:blue", "o")]
    if any(r["gswlc_logM"] is not None for r in rows):
        refs.append(("gswlc", "GSWLC-2", "tab:orange", "s"))
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.6))
    for ax, q, lab in ((axes[0], "logM", r"$\log\,M_\star\ [M_\odot]$"),
                       (axes[1], "logSFR", r"$\log\,\mathrm{SFR}\ [M_\odot\,\mathrm{yr}^{-1}]$")):
        allv = []
        for key, name, col, mk in refs:
            for r in rows:
                x = r[f"{key}_{q}"]
                if x is None or (isinstance(x, float) and math.isnan(x)):
                    continue
                y = r[q]
                allv += [x, y]
                if q == "logSFR" and r["sfr_is_limit"]:
                    ax.errorbar(x, y, yerr=0.25, uplims=True, fmt=mk, mfc="white", color=col, ms=6)
                else:
                    yerr = r["logM_err"] if q == "logM" else [[r["logSFR_err_lo"]], [r["logSFR_err_hi"]]]
                    ax.errorbar(x, y, yerr=yerr, fmt=mk, color=col, ms=6, capsize=2)
            ax.plot([], [], mk, color=col, label=name)
        if allv:
            lo, hi = min(allv) - 0.4, max(allv) + 0.4
            ax.plot([lo, hi], [lo, hi], "k--", lw=1, label="1:1")
            ax.set_xlim(lo, hi); ax.set_ylim(lo, hi)
        ax.set_xlabel("catalogue " + lab)
        ax.set_ylabel("this pipeline (CIGALE) " + lab)
        ax.legend(fontsize=9)
    axes[1].set_title("open symbols with arrows = upper limits", fontsize=9)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def offsets(rows, log=print):
    """Average difference (pipeline - catalogue) and scatter, in dex."""
    for key, name in (("mpa", "MPA-JHU"), ("gswlc", "GSWLC-2")):
        for q in ("logM", "logSFR"):
            d = [r[q] - r[f"{key}_{q}"] for r in rows
                 if r[f"{key}_{q}"] is not None and not (q == "logSFR" and r["sfr_is_limit"])]
            if len(d) >= 2:
                log(f"  {q:7s} vs {name:8s}: offset {np.mean(d):+.2f} dex, scatter {np.std(d, ddof=1):.2f} dex (N={len(d)})")
            elif len(d) == 1:
                log(f"  {q:7s} vs {name:8s}: difference {d[0]:+.2f} dex (N=1)")
