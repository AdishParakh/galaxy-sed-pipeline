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

It was built from the method of a student research project on 15 SDSS galaxies (Parakh & Bhat). For those
galaxies it reproduces the project's photometry to within 0.1%, and for the three galaxies tested it gives the same
masses and SFRs (see [Testing](#testing)). **Read [How far to trust the results](#how-far-to-trust-the-results)
before you use the numbers.**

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
In our small sample, fitting only *ugriz* gave SFRs about 0.7 dex (a factor of 5) higher than the GSWLC-2 catalogue
for three spirals. Adding GALEX and WISE brought them to within about 0.2 dex, and the infrared data made most of the
difference. Fits to fake galaxies with known SFRs showed the same bias. So the tool uses all three surveys unless you
tell it not to.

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
- **chi2_red**: how well the best model fits. Around 1 is what you want. Above about 2 is a poor fit, because a 10%
  error is already added to every band: look at the SED plot, and don't trust the small errors. Far below 1 means
  the data can't tell the models apart.
- **mpa_…, gswlc_…**: values from published catalogues for comparison.

Most values come with an error (`_err`): the spread of CIGALE's probability distribution. It only covers models inside
the grid, so **the real uncertainty is larger**, especially when `_err` is close to zero.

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
Quasars, stars and objects whose redshift SDSS marks as unreliable (`zWarning` not 0) are skipped, with a
message saying why.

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

The tool was tested against the project's own fits (GALEX + SDSS + WISE):

- **Photometry:** for all 15 galaxies, every flux in the tool's input file agrees with the paper's input file to within 0.1%.
- **Fit results:** see the table below for 3 galaxies (one of each type).

| Galaxy (objID) | Type | log M\* project | log M\* tool | log SFR project | log SFR tool |
|---|---|---|---|---|---|
| 1237657242433814670 | spiral | 9.437 ± 0.020 | 9.437 ± 0.020 | −0.79 | −0.79 ± 0.02 |
| 1237650372091510867 | irregular | 9.269 ± 0.138 | 9.269 ± 0.138 | −0.32 | −0.33 +0.06/−0.07 |
| 1237662236393078932 | elliptical/lenticular | 10.200 ± 0.058 | 10.200 ± 0.058 | < −3.32 | < −3.32 (upper limit) |

The results are the same because the tool uses the same data, the same conversions and the same CIGALE settings.
So this shows that the tool repeats the project's method correctly. It does not show that the method is right.
The whole run (download + fit + plots) took 4 minutes on a MacBook.

The parts that need no internet and no CIGALE have automatic tests. To run them:

```bash
pip install pytest
pytest
```

## How far to trust the results

What we found when we compared our 15 galaxies with [GSWLC-2](https://salims.pages.iu.edu/gswlc/), a catalogue made
with CIGALE and more careful photometry:

- **SFRs of star-forming galaxies:** on average about 0.2 dex below GSWLC-2, but single galaxies were up to 0.5 dex low.
- **Masses of spirals:** about 0.36 dex *below* GSWLC-2. Part of the reason is the simple star-formation history,
  which can miss the mass in old stars.
- **Masses of elliptical/lenticular galaxies:** within about 0.05 dex on average.
- **SFRs of galaxies that have stopped forming stars:** not measured at all, only (model-dependent) limits.

These numbers come from 13 galaxies, so treat them as a rough guide. GSWLC-2 is not "the truth" either.

## Other limitations

- **Only SDSS galaxies with a spectrum.** The tool needs an SDSS objID and a spectroscopic redshift.
- **Mixed apertures.** SDSS, GALEX and WISE measure slightly different parts of each galaxy. A 10% extra error
  is added to every band to allow for this, but very large, nearby galaxies may still be measured badly.
- **WISE magnitudes.** The tool uses the elliptical-aperture magnitudes when they exist. For small galaxies their W3
  value can be fainter than the standard one (by up to 0.8 mag in our sample), which can lower the SFR.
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

Written by Adish Parakh. MIT licence.

**Use of AI tools:** the AI assistant Claude (Anthropic) was used to help write the code and documentation.
