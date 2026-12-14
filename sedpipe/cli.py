"""The `sedpipe` command.

    sedpipe run galaxies.txt                  # fetch photometry, run CIGALE, make the table and plots
    sedpipe run galaxies.txt --optical-only   # only SDSS ugriz (like the paper's run 1)
    sedpipe run galaxies.txt --quick          # smaller model grid, for a fast first try
    sedpipe fetch galaxies.txt                # only download photometry and write CIGALE's input file

galaxies.txt has one SDSS objID per line (anything after a # is ignored; commas are fine too).
"""
import argparse
import json
import math
import re
import sys
import time
from pathlib import Path

from . import __version__, cigale_run, photometry, results


def read_ids(path):
    ids = []
    for line in Path(path).read_text().splitlines():
        line = line.split("#")[0]
        ids += re.findall(r"\b\d{18,19}\b", line)
    seen, out = set(), []
    for i in ids:
        if i not in seen:
            seen.add(i); out.append(i)
    if not out:
        raise SystemExit(f"No SDSS objIDs (18-19 digit numbers) found in {path}")
    return out


def fetch(args, outdir):
    ids = read_ids(args.galaxies)
    rows, info = photometry.build_table(ids, use_uv=not args.optical_only, use_ir=not args.optical_only)
    if not rows:
        raise SystemExit("None of the galaxies could be used.")
    for r in rows:
        info[r["id"][1:]]["nbands"] = sum(1 for b in photometry.ALL_BANDS
                                          if b in r and not math.isnan(r[b]))
    bands = photometry.write_cigale_input(rows, outdir / "galaxies_cigale.txt")
    (outdir / "galaxy_info.json").write_text(json.dumps(info, indent=1))
    print(f"\nWrote {outdir / 'galaxies_cigale.txt'}  ({len(rows)} galaxies, bands: {', '.join(bands)})")
    return rows, info, bands


def cmd_fetch(args):
    outdir = Path(args.out); outdir.mkdir(parents=True, exist_ok=True)
    fetch(args, outdir)


def cmd_run(args):
    t0 = time.time()
    outdir = Path(args.out); outdir.mkdir(parents=True, exist_ok=True)
    print(f"sedpipe {__version__}: results will go in {outdir.resolve()}\n")
    rows, info, bands = fetch(args, outdir)

    print("\nWriting pcigale.ini ...")
    cigale_run.write_config(outdir, outdir / "galaxies_cigale.txt", bands, cores=args.cores,
                            grid="quick" if args.quick else "standard", mock=args.mock)
    cigale_run.run(outdir)

    gsw = results.read_gswlc(args.gswlc, list(info)) if args.gswlc else None
    table = results.summarise(outdir / "out" / "results.fits", info, gsw)
    results.write_csv(table, outdir / "results.csv")
    results.print_table(table)
    print("Comparison with published catalogues (pipeline minus catalogue):")
    results.offsets(table)
    if not args.no_plots:
        results.comparison_plot(table, outdir / "comparison.png")
        cigale_run.sed_plots(outdir)
    print(f"\nDone in {(time.time() - t0) / 60:.1f} min. Main outputs:")
    print(f"  {outdir / 'results.csv'}            the table (columns explained in columns_explained.txt)")
    if not args.no_plots:
        print(f"  {outdir / 'comparison.png'}         CIGALE vs MPA-JHU" + (" and GSWLC" if gsw else ""))
        print(f"  {outdir / 'out'}/*_best_model.png  the fitted SED of each galaxy")
    print(f"  {outdir / 'out' / 'results.fits'}   everything CIGALE computed")


def main(argv=None):
    p = argparse.ArgumentParser(prog="sedpipe", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name, helptext in (("run", "fetch photometry and fit it with CIGALE"),
                           ("fetch", "only fetch photometry and write CIGALE's input file")):
        s = sub.add_parser(name, help=helptext)
        s.add_argument("galaxies", help="text file with one SDSS objID per line")
        s.add_argument("-o", "--out", default="sedpipe_output", help="output folder (default: sedpipe_output)")
        s.add_argument("--optical-only", action="store_true",
                       help="use only SDSS ugriz, no GALEX or WISE (less reliable SFRs)")
        if name == "run":
            s.add_argument("--quick", action="store_true", help="smaller model grid: faster, less precise")
            s.add_argument("--cores", type=int, help="CPU cores CIGALE may use (default: all but one)")
            s.add_argument("--gswlc", help="path to a GSWLC-2 file (e.g. GSWLC-X2.dat) to compare with")
            s.add_argument("--mock", action="store_true",
                           help="also run CIGALE's mock test (checks how well each quantity can be recovered)")
            s.add_argument("--no-plots", action="store_true", help="skip the plots")
    args = p.parse_args(argv)
    try:
        {"run": cmd_run, "fetch": cmd_fetch}[args.cmd](args)
    except KeyboardInterrupt:
        sys.exit("\nStopped.")


if __name__ == "__main__":
    main()
