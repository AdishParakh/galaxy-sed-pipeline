"""Write pcigale.ini and run CIGALE.

The starting point is templates/pcigale.ini, the exact configuration of run 2 in the paper:
delayed star-formation history (no burst), Bruzual & Charlot (2003) stars with a Chabrier IMF,
nebular emission, a Calzetti-type attenuation law with a free slope, and Draine & Li (2014) dust emission.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

from configobj import ConfigObj

TEMPLATES = Path(__file__).resolve().parent / "templates"

# Quantities CIGALE estimates for every galaxy (its "Bayesian" estimate = mean and spread of the PDF).
VARIABLES = ["sfh.sfr", "sfh.sfr10Myrs", "sfh.sfr100Myrs", "sfh.age_main", "sfh.tau_main",
             "stellar.m_star", "stellar.m_star_log", "stellar.age_m_star", "stellar.metallicity",
             "attenuation.E_BVs", "attenuation.powerlaw_slope", "attenuation.galex.FUV",
             "attenuation.generic.bessell.V", "dust.luminosity"]

# A smaller model grid for a quick try (about 1 minute instead of about 7).
QUICK = {
    "sfhdelayed": {"tau_main": "200, 1000, 3000, 8000", "age_main": "1000, 3000, 6000, 10000, 12000"},
    "bc03": {"metallicity": "0.008, 0.02"},
    "dustatt_modified_starburst": {"E_BV_lines": "0.0, 0.05, 0.1, 0.2, 0.4, 0.8", "powerlaw_slope": "-0.25, 0.0"},
    "dl2014": {"qpah": "2.50", "umin": "1.0, 5.0"},
}


def find_pcigale():
    """pcigale normally sits next to the Python that runs this tool (same virtual environment)."""
    here = Path(sys.executable).parent / "pcigale"
    if here.exists():
        return str(here)
    found = shutil.which("pcigale")
    if found:
        return found
    raise SystemExit("Could not find CIGALE (the 'pcigale' command). "
                     "Activate CIGALE's environment first, e.g.  source ~/cigale/venv/bin/activate")


def write_config(workdir, data_file, bands, cores=None, grid="standard", mock=False):
    workdir = Path(workdir)
    shutil.copy(TEMPLATES / "pcigale.ini.spec", workdir / "pcigale.ini.spec")
    cfg = ConfigObj(str(TEMPLATES / "pcigale.ini"), encoding="utf8")
    cfg.filename = str(workdir / "pcigale.ini")
    cfg["data_file"] = os.path.basename(data_file)
    cfg["cores"] = str(cores or max(1, (os.cpu_count() or 2) - 1))
    cfg["bands"] = [c for b in bands for c in (b, b + "_err")]
    p = cfg["sed_modules_params"]
    has_ir = any(b.startswith("wise.") for b in bands)
    has_uv = any(b.startswith("galex.") for b in bands)
    if not has_ir:   # nothing constrains the dust emission: fix it (as in the paper's run 1)
        p["dl2014"]["qpah"], p["dl2014"]["umin"] = "2.5", "1.0"
    if not (has_ir or has_uv):  # optical only: fixed attenuation slope (run 1)
        p["dustatt_modified_starburst"]["powerlaw_slope"] = "0.0"
    if grid == "quick":
        for mod, vals in QUICK.items():
            for k, v in vals.items():
                if mod == "dl2014" and not has_ir:
                    continue
                if k == "powerlaw_slope" and not (has_ir or has_uv):
                    continue
                p[mod][k] = [x.strip() for x in v.split(",")]
    a = cfg["analysis_params"]
    a["variables"] = VARIABLES
    a["bands"] = bands
    a["mock_flag"] = "True" if mock else "False"
    a["save_best_sed"] = "True"
    cfg.write()
    return workdir / "pcigale.ini"


def run(workdir, log=print):
    """Run `pcigale run` inside workdir. CIGALE writes its results to workdir/out/."""
    workdir = Path(workdir)
    pcigale = find_pcigale()
    if (workdir / "out").exists():  # CIGALE would rename it; we keep things simple and replace it
        shutil.rmtree(workdir / "out")
    log("Running CIGALE (this builds every model in the grid, then fits each galaxy) ...")
    with open(workdir / "cigale.log", "w") as lf:
        proc = subprocess.Popen([pcigale, "run"], cwd=workdir, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True)
        for line in proc.stdout:
            lf.write(line)
            s = line.strip()
            if s and ("models" in s.lower() or "error" in s.lower() or "warning" in s.lower()
                      or "done" in s.lower() or "%" in s):
                log("   " + s[-110:])
        proc.wait()
    if proc.returncode != 0 or not (workdir / "out" / "results.fits").exists():
        raise SystemExit(f"CIGALE failed. Look at {workdir / 'cigale.log'} for the reason.")


def sed_plots(workdir, log=print):
    """Draw the observed photometry and best-fitting model of each galaxy (CIGALE's own plotter)."""
    exe = Path(find_pcigale()).with_name("pcigale-plots")
    log("Drawing SED plots ...")
    subprocess.run([str(exe), "sed", "--format", "png", "--nologo"], cwd=workdir,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
