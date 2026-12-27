"""Tests that need neither the internet nor CIGALE. Run with:  pytest"""
import math

import pytest

from sedpipe import cigale_run, cli, photometry, results


def test_ab_zero_point():
    # a source of magnitude 8.9 (AB) has a flux of 1 Jy = 1000 mJy
    assert photometry.mag_to_mjy(8.9) == pytest.approx(1000)
    # 2.5 magnitudes fainter is 10 times fainter
    assert photometry.mag_to_mjy(11.4) == pytest.approx(100)


def test_flux_error():
    # for small errors, 0.01 mag is about 0.92% in flux
    assert photometry.flux_err(100, 0.01) == pytest.approx(0.921, abs=1e-3)


def test_read_ids_skips_comments_and_repeats(tmp_path):
    f = tmp_path / "g.txt"
    f.write_text("# my galaxies 1111111111111111111\n1237657242433814670\n1237650372091510867, 1237657242433814670\n")
    assert cli.read_ids(f) == ["1237657242433814670", "1237650372091510867"]


def test_read_ids_empty_file(tmp_path):
    f = tmp_path / "g.txt"
    f.write_text("no numbers here\n")
    with pytest.raises(SystemExit):
        cli.read_ids(f)


def wise_row(**kw):
    row = {f"w{i}{k}": "" for i in range(1, 5) for k in ("mpro", "sigmpro", "gmag", "gerr")}
    row.update({k: str(v) for k, v in kw.items()})
    return row


def test_wise_uses_aperture_magnitudes_when_they_exist(monkeypatch):
    r = wise_row(w1mpro=13.0, w1sigmpro=0.02, w1gmag=12.3, w1gerr=0.01, w4mpro=8.5)
    monkeypatch.setattr(photometry.web, "irsa_allwise", lambda *a: [r])
    row, notes = photometry.wise_fluxes(0, 0)
    assert row["wise.W1"] == pytest.approx(photometry.mag_to_mjy(12.3 + 2.699))
    # W4 has no error: a non-detection, given to CIGALE as an upper limit (negative error)
    assert row["wise.W4_err"] == pytest.approx(-row["wise.W4"] / 2)


def test_wise_without_aperture_magnitudes(monkeypatch):
    r = wise_row(w1mpro=13.0, w1sigmpro=0.02, w3mpro=10.0, w3sigmpro=0.05)
    monkeypatch.setattr(photometry.web, "irsa_allwise", lambda *a: [r])
    row, notes = photometry.wise_fluxes(0, 0)
    assert math.isnan(row["wise.W1"])                     # dropped: it would miss light
    assert row["wise.W3_err"] > 0.30 * row["wise.W3"]     # 30% extra error


def test_galex_takes_the_deepest_observation(monkeypatch):
    base = dict(distance_arcmin=0.01, e_bv=0.0, survey="AIS", nuv_mag=-999, nuv_magerr=-999, nuv_exptime=0)
    obs = [dict(base, fuv_mag=18.0, fuv_magerr=0.1, fuv_exptime=100), dict(base, fuv_mag=18.2, fuv_magerr=0.02, fuv_exptime=2000)]
    monkeypatch.setattr(photometry.web, "mast_galex", lambda *a: obs)
    row, notes = photometry.galex_fluxes(0, 0)
    assert row["galex.FUV"] == pytest.approx(photometry.mag_to_mjy(18.2))
    assert math.isnan(row["galex.NUV"])


@pytest.mark.parametrize("spec_class, z_warning, redshift, ok", [
    ("GALAXY", "0", "0.02", True),
    ("QSO", "0", "1.49", False),       # a quasar: the models have no quasar light
    ("STAR", "0", "0.0001", False),
    ("GALAXY", "4", "0.64", False),    # SDSS says this redshift is not reliable
    ("GALAXY", "0", "null", False),    # no spectrum
])
def test_only_galaxies_with_reliable_redshifts_are_accepted(monkeypatch, spec_class, z_warning, redshift, ok):
    r = {"redshift": redshift, "spec_class": spec_class, "z_warning": z_warning, "ra": "1", "dec": "2",
         "lgm_tot_p50": "10", "sfr_tot_p50": "0"}
    for b in "ugriz":
        r.update({f"cModelMag_{b}": "16", f"cModelMagErr_{b}": "0.01", f"extinction_{b}": "0.1"})
    monkeypatch.setattr(photometry, "fetch_sdss", lambda ids: {"1": r})
    rows, info = photometry.build_table(["1"], use_uv=False, use_ir=False, log=lambda s: None)
    assert (len(rows) == 1) == ok


def test_input_table_leaves_out_bands_nobody_has(tmp_path):
    nan = float("nan")
    rows = [{"id": "J1", "redshift": 0.02, "sloan.sdss.r": 2.0, "sloan.sdss.r_err": 0.1, "galex.FUV": nan, "galex.FUV_err": nan}]
    assert photometry.write_cigale_input(rows, tmp_path / "in.txt") == ["sloan.sdss.r"]
    assert (tmp_path / "in.txt").read_text().splitlines()[0] == "# id redshift sloan.sdss.r sloan.sdss.r_err"


def test_optical_only_config_fixes_dust_slope(tmp_path):
    from configobj import ConfigObj
    ini = cigale_run.write_config(tmp_path, tmp_path / "in.txt", photometry.BANDS_SDSS, cores=2)
    p = ConfigObj(str(ini), encoding="utf8")["sed_modules_params"]
    assert p["dustatt_modified_starburst"]["powerlaw_slope"] == "0.0"
    assert p["dl2014"]["umin"] == "1.0"


def test_upper_limit_rule(tmp_path):
    """If the error is as large as the SFR itself, the result must be reported as a limit."""
    from astropy.table import Table
    names = ["bayes.stellar.m_star", "bayes.stellar.m_star_log", "bayes.stellar.m_star_log_err",
             "bayes.sfh.sfr100Myrs", "bayes.sfh.sfr100Myrs_err", "bayes.dust.luminosity"]
    t = Table(rows=[("J1", 1e10, 10.0, 0.1, 1.0, 0.1, 1e36), ("J2", 1e10, 10.0, 0.1, 0.001, 0.003, 0.0),
                    ("J3", 1e10, 10.0, 0.1, 0.0, 0.0, 0.0)], names=["id"] + names)
    t.write(tmp_path / "r.fits")
    a, b, c = results.summarise(tmp_path / "r.fits", {})
    assert not a["sfr_is_limit"] and a["logSFR"] == pytest.approx(0)
    assert b["sfr_is_limit"] and b["logSFR"] == pytest.approx(math.log10(0.004))
    assert c["sfr_is_limit"]                              # an SFR of exactly zero must not crash
