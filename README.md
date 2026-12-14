# galaxy-sed-pipeline

**Give it a list of SDSS galaxies. Get back their stellar masses, star formation rates, dust and stellar ages.**

Measuring how much mass is in a galaxy's stars, and how fast it is making new stars, normally takes a lot of
manual work. You look up the galaxy's brightness in many wavelengths (ultraviolet from GALEX, optical from
SDSS, infrared from WISE). You convert every magnitude into a flux, write an input file and a configuration
file for the fitting program [CIGALE](https://cigale.lam.fr), run it, and then dig the numbers out of its output.

This tool does all of those steps with one command:

```bash
sedpipe run my_galaxies.txt
```

It was built from the method of the paper *"Stellar masses and star formation rates of 15 SDSS galaxies
with CIGALE"* (Parakh & Bhat). On those galaxies it reproduces the paper's photometry to within 0.1%,
and its masses and SFRs match the paper's to within the stated uncertainties (see [Testing](#testing)).

---

## What it does, step by step

1. **Reads your list** of SDSS object IDs (the 18–19 digit `objID` numbers).
2. **Asks SDSS** (SkyServer, DR18) for each galaxy's position, redshift and *u g r i z* magnitudes,
   plus the MPA-JHU mass and SFR so you can compare at the end.
3. **Asks MAST** for GALEX ultraviolet (FUV, NUV) measurements, and **IRSA** for WISE infrared (W1–W4).
4. **Converts** every magnitude into a flux in milli-Jansky, removing Milky Way dust and putting all bands
   on the same (AB) magnitude system. The exact rules are written at the top of
   [`sedpipe/photometry.py`](sedpipe/photometry.py).
5. **Writes** CIGALE's input table and its settings file `pcigale.ini`.
6. **Runs CIGALE**, which builds about 59,000 model galaxies for each redshift and finds which ones match each real galaxy.
7. **Makes a results table** (`results.csv`) and plots.

### Why use ultraviolet and infrared data?

Young stars shine in the ultraviolet, but dust absorbs that light and re-emits it in the infrared.
With only optical data, a dusty galaxy and an old galaxy can look the same (the *age–dust degeneracy*).
In the paper, fitting only *ugriz* overestimated the SFRs of spiral galaxies by about 0.7 dex (a factor of 5).
Adding GALEX and WISE fixed it. So the tool uses all three surveys unless you tell it not to.

---

## What you get

In the output folder (default `sedpipe_output/`):

| File | What it is |
|---|---|
| `results.csv` | The main table, one row per galaxy. Opens in Excel, Numbers or Google Sheets. |
| `columns_explained.txt` | What every column of `results.csv` means, with units. |
| `comparison.png` | Your masses and SFRs plotted against the MPA-JHU (and optionally GSWLC) catalogues. |
| `out/J<objID>_best_model.png` | The galaxy's measured brightness at each wavelength with the best-fitting model drawn through it. |
| `galaxies_cigale.txt`, `pcigale.ini` | The exact input and settings given to CIGALE, so anyone can check or rerun it. |
| `galaxy_info.json` | Which GALEX and WISE measurements were used for each galaxy, and why. |
| `out/results.fits` | Everything CIGALE computed. |

The columns of `results.csv`:

- **logM**: stellar mass, as log10 of solar masses. 10.0 means 10 billion Suns.
- **logSFR**: star formation rate over the last 100 million years, as log10 of solar masses per year.
  If `sfr_is_limit` is True, the galaxy forms so few stars that the SFR can't be measured,
  and the number is an *upper limit* (it is at most this). This is normal for elliptical galaxies.
- **logsSFR**: specific SFR = SFR ÷ mass. It tells you how quickly the galaxy is growing compared with its size.
  Around −10 or higher means star-forming, around −11 or lower means quiescent.
- **E_BV_stars, A_FUV, A_V**: how much dust dims the starlight (in magnitudes).
- **age_mass_Gyr**: average age of the stars, weighted by mass, in billions of years.
- **tau_Gyr**: how quickly star formation is fading (the time-scale of the star-formation history).
- **logLdust**: total light absorbed and re-emitted by dust. It only means something when WISE data are present.
- **metallicity**: amount of elements heavier than helium. **Photometry barely constrains this**, so treat it as a rough guess.
- **chi2_red**: how well the best model fits. Values between about 0.2 and 3 are fine. Much larger means
  something is wrong with the data or the models.
- **mpa_…, gswlc_…**: values from published catalogues for comparison.

Every value comes with an error (`_err`): the spread of CIGALE's probability distribution.

---

## Installing it (once)

You need a Mac or Linux computer with Python 3.10 or newer. Every command below goes into the Terminal app.

### 1. Install CIGALE

CIGALE is not in Python's usual package store (PyPI), so it is installed from its own download.

```bash
python3 -m venv ~/cigale/venv            # a private Python environment for CIGALE
source ~/cigale/venv/bin/activate         # switch it on (do this in every new Terminal window)
cd ~/cigale
curl -LO https://gitlab.lam.fr/cigale/cigale/-/archive/v2025.1/cigale-v2025.1.tar.gz
tar xzf cigale-v2025.1.tar.gz
cd cigale-v2025.1
pip install "numpy<2.4"                   # CIGALE 2025.1 needs an older numpy
pip install -e .
python setup.py build                     # builds CIGALE's model database (takes a few minutes)
```

If the download link has moved, get the latest version from <https://cigale.lam.fr/download/>.
If `pip` fails with a certificate error (common on school networks), add `--use-feature=truststore`
to each `pip install` command.

To check it worked, run `pcigale`: it should print a CIGALE banner.

### 2. Install this tool

```bash
source ~/cigale/venv/bin/activate
git clone https://github.com/AdishParakh/galaxy-sed-pipeline.git
cd galaxy-sed-pipeline
pip install -e .
```

Now the `sedpipe` command exists whenever CIGALE's environment is switched on.

---

## Using it

### 1. Make a list of galaxies

Write a plain text file with one SDSS objID per line. Lines starting with `#` are comments.

```
# my galaxies
1237657242433814670
1237650372091510867
```

You can get objIDs from the [SDSS SkyServer](https://skyserver.sdss.org/dr18) (for example with an SQL query
or the Navigate tool). The galaxies need an SDSS spectrum, because the tool uses the spectroscopic redshift.

### 2. Run it

```bash
source ~/cigale/venv/bin/activate
sedpipe run my_galaxies.txt -o my_results
```

It prints what it finds for each galaxy, then CIGALE's progress, then a summary table. Most of the time goes
into building the model galaxies: CIGALE builds about 59,000 models for every different redshift, which takes
roughly 45 seconds per galaxy on a laptop. So 3 galaxies take about 4 minutes and 15 galaxies about 12.

### Options

| Option | What it does |
|---|---|
| `-o FOLDER` | Where to put the results (default `sedpipe_output`). |
| `--quick` | Smaller model grid. Roughly twice as fast. Good for a first try, less precise. |
| `--optical-only` | Use only SDSS *ugriz*, like the paper's run 1. Faster, but SFRs of dusty galaxies become unreliable. |
| `--gswlc FILE` | Also compare with the GSWLC-2 catalogue. Download `GSWLC-X2.dat` from <https://salims.pages.iu.edu/gswlc/> first. |
| `--mock` | Also run CIGALE's *mock test*: it fits fake galaxies with known answers to show how well each quantity can be recovered. |
| `--cores N` | How many processor cores CIGALE may use (default: all but one). |
| `--no-plots` | Skip the plots. |

`sedpipe fetch my_galaxies.txt` only downloads the photometry and writes CIGALE's input file, without fitting.

Try it on the examples:

```bash
sedpipe run examples/three_galaxies.txt -o test_run
```

---

## Testing

The tool was tested against the paper's run 2 (GALEX + SDSS + WISE):

- **Photometry:** for all 15 galaxies, every flux in the tool's input file agrees with the paper's input file to within 0.1%.
- **Fit results:** see the table below for 3 galaxies (one of each type).

| Galaxy (objID) | Type | log M\* paper | log M\* tool | log SFR paper | log SFR tool |
|---|---|---|---|---|---|
| 1237657242433814670 | spiral | 9.437 ± 0.020 | 9.437 ± 0.020 | −0.79 | −0.79 ± 0.02 |
| 1237650372091510867 | irregular | 9.269 ± 0.138 | 9.269 ± 0.138 | −0.32 | −0.33 +0.06/−0.07 |
| 1237662236393078932 | elliptical/lenticular | 10.200 ± 0.058 | 10.200 ± 0.058 | < −3.32 | < −3.32 (upper limit) |

The results are the same as the paper's to the last decimal place, because the tool uses the same data,
the same conversions and the same CIGALE settings. The whole run (download + fit + plots) took 4 minutes on a MacBook.

## Things to know (limitations)

- **Only SDSS galaxies with a spectrum.** The tool needs an SDSS objID and a spectroscopic redshift.
- **Mixed apertures.** SDSS, GALEX and WISE measure slightly different parts of each galaxy. A 10% extra error
  is added to every band to allow for this, but very large, nearby galaxies may still be measured badly.
- **Quiescent galaxies.** For galaxies that have stopped forming stars, the SFR is model-dependent and usually only an upper limit.
- **No AGN component.** A galaxy with an active nucleus can have its infrared, and so its SFR, overestimated.
- **Metallicity** is poorly constrained by photometry.
- **The model grid is fixed** (delayed star-formation history, Bruzual & Charlot 2003 stars with a Chabrier IMF,
  nebular emission, a modified Calzetti dust law, and Draine & Li 2014 dust emission). To change it,
  edit `sedpipe/templates/pcigale.ini`.

## Credits and citations

If you use this tool, please cite CIGALE (Boquien et al. 2019, A&A 622, A103) and acknowledge the
surveys whose data it downloads: SDSS, GALEX (via MAST) and WISE/AllWISE (via IRSA). If you compare
with the catalogues, cite MPA-JHU (Kauffmann et al. 2003; Brinchmann et al. 2004) and GSWLC (Salim et al. 2016, 2018).

Written by Adish Parakh, with help from Claude (Anthropic). MIT licence.
