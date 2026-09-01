![logo](../tmo-utils/logos/SLAC-lab-hires.png)
# Pre-processing at TMO

> **Layout note:** this directory is the importable package `tmo_preproc`. Runnable mains and the Slurm launcher live in `launchers/`, Python config modules in `configs/`, tests in `tests/`, and docs in `docs/`.
>
> Run the mains as modules with the repo root on `PYTHONPATH` — the module path is `tmo_preproc.launchers.<name>`:
>
> ```bash
> PYTHONPATH=<repo-root> python -m tmo_preproc.launchers.tab -r <run> -e <exp> -c <config>
> ```
>
> or via `launchers/submit.sh`, which sets `PYTHONPATH` itself and submits to Slurm.
>
> Command examples further down that reference `ops_mbesFZP.*` or `bindefs.py` predate the current `tab.py`/`op.py` launchers and are stale — `bindefs.py` no longer exists in the repository.

## Application 1: 1D Spectra Tabulation
Using small data in psana, we tabulate singleshot <=1D data into an h5 file for each run. Each single-shot quantity is tabulated into a h5 dataset, including
1. Event codes
2. MBES: baseline-corrected and then hit-found
3. FZP:
4. ion-ToF:
5. ATM:

To run this pre-processing application:
```bash
./launchers/submit.sh -m tab -r [run-number] -e [experiment] -c [config]
```
The same launcher runs the outer-product application with `-m op`. `-c` takes either a bare
config suffix (resolved inside `configs/`) or a path to a `.py` config anywhere on disk.
Optional flags include:
1. `-w` for saving full waveforms. **NOTE**: this is only to be used as a spot check to check hitfinding and should not be used by default as extremely large preprocessed files will be generated.

### Outer product of tabulated data using Dask
The outer product of different pairs of detectors can be computed from the tabulated data using dask which offers roughly a 5x speed improvement as compared to using a single node. A minimum working example can be found at /sdf/home/i/isele/shared/TMO/MWE/dask_mwe.ipynb.

## Application 2: FZPxMBES Outer-Product Accumulation
Using `OutProdStreamer` in [tmo-utils](https://github.com/slac-lcls-tmo/tmo-utils), we accumulate the outer product of multiple pairs of <=1D data, along with the average of these <=1D data.
With these outer-products and average data combined, the sample covariance and further derived correlation metrics (such as partial covariance) can be evaluated.
In this application, the outer-product between (FZP, MBES_inner) and (FZP, MBES_outer) are accumulated by an `OutProdStreamer` instance `opstream`.

### Inputs
1. Abstract names of variables, specified by a dictionary `opconfig['keymap']`. The default convention is `'A':'fzp', 'B':'hsd_in', 'D':'hsd_out'`, where "A" is the abstract name of FZP spectra, "B" and "D" are the abstract names of MBES spectra on the inner and outer anodes, respectively. This nomenclature is customizable as long as other inputs are updated consistently.
2. Requested quantities, named in a list `opconfig['regnames']`. Three patterns of strings are allowed in this list:
   | Pattern | Requested quantity | Example |
   |---------| ------------------ |---------|
   |Single abstract name | Mean spectrum | `"A"` requests the mean FZP spectrum |
   |Two abstract names bridged with lower-case "t" | normalized Outer product | `"AtB"` requests the (FZP, MBESinner) outer product |
   |Two abstract names led with lower-case "c"  | Covariance |  `"cAB"` requests the (FZP, MBESinner) covariance |
3. `opconfig['chunk_size']`: Number of shots cached in a chunk prior to summation with the historical sum.
4. `opconfig['dims']`: a dictionary specifying the dimensions of each single-shot spectrum. Required when using the [binning functionality](#Binning), optional otherwise.
```python
## For example, 
opconfig = {"keymap":{'A':'fzp', 'B':'hsd_in'}, # only interested in these two spectrometers, hsd_out not required when Running
             "regnames":["A", "B", "AtA", "AtB"], # requests 1. mean FZP spectrum, 2. mean inner-anode e- spectrum, 3. (FZP, FZP) outer product, and 4. (FZP, hsd_in) outer product
             "chunk_size":100,
             "dims": {"hsd_in": 25000, "fzp": 800} # prescribe the length of single-shot hsd_in spectrum and FZP spectrum
           }
opstream = OutProdStreamer(opconfig, smd) # smd is a psana SmallData instance, employed to foresee which cores can receive events
## End of example
```
5. If using the [binning functionality](#Binning), define function `calc_binidx` in section "Customization 2" in `ops_mbesFZP.py`.

### Running
Gather single-shot data in a dictionary then input to the accumulator `opstream` by calling method `opstream.run`.
```python
## In the same example as above,
opstream.run({"fzp":fzpspec, "hsd_in":hf_MBES_inner}) # fzpspec, hf_MBES_inner are processed single-shot spectra.
## End of example
```
In this application, we conduct both background subtraction and hit-finding for the MBES and background subtraction for the FZP, as specified by functions `find_peaks` and `rm_fzp_baseline`.
All the processing prior to `opstream.run` are customizable, so the input also incorporates
5. Single-shot signal-processing functions: background subtraction? hit-finding? 

### Outputs
All outputs are in a h5 file whose name will be printed out in the console or log file. 
In this file:
1. Group "op_keymap" logs the nomeclature. To read the keymap
```python
with h5py.File(outH5Fname) as fh:
    keymap = dict(fh["op_keymap"].attrs)
```
2. Datasets saving the normalized outer-product or average spectrum. **Note** the outer products have been normalized by the total Nshot. For example, `A.T @ B / Nshot`.
3. Groups "FZPcfg" and "MBEScfg" logs the configurations of the single-shot spectra processing. Check them out as
```python
with h5py.File(outH5Fname) as fh:
    print(dict(fh["MBEScfg"].attrs))
    print(dict(fh["MBEScfg/hit_inner"].attrs))
```
4. Dataset "BINEDGES" saves the bins used to sort the data. It can be either an array or a string that fully describes the bins.


### Options
Full help docstring:
```bash
python ops_mbesFZP.py --help
```
#### Accumulate Whole Run
```bash
sbatch ops_mbesFZP.sh -r [run-number]
```
#### Binning
```bash
sbatch ops_mbesFZP.sh -r [run-number] -n=[number of bins] -b0=[lower bound] -b1=[upper bound]
```
The binning functionality enables the application to accumulate outer product for each bin independently. A bin is a subset of data where the value of a parameter, aka "bin value", falls in an interval. Calculation of the bin value is defined in function `calc_binval(bindet, evt)`, so it must be adapted for the desired application. Example binning parameter could be GMD, XGMD, LXT value, or ATM edge position. 

When the binnning functionality is in use, the output datasets in the output H5 file acquires an additional dim0 as the number of bins =[Nbins] in the command.

For exmaple, to bin by lxt_ttc. 

1. Make sure in `ops_mbesFZP.py` section Customization 2, function `calc_gslxt_binidx` is imported as `calc_binidx`
```python
from bindefs import prep_gslxt_binedges 
from bindefs import calc_gslxt_binidx as calc_binidx
opconfig["bindet"] = ["timing", "lxt_ttc", 'scan']
# Assigning BINEDGES here will override the inputs -b0 & -b1
BINEDGES = prep_gslxt_binedges(get_scantab_fpath())
```
2. Run
```bash
sbatch ops_mbesFZP.sh -r [runnum] -n -1 --suffix=[a-good-tag]
# -n -1 for auto-detection from the scantab
```

## Application 3: FZPxMRCO Outer-Product Accumulation
### 3.1 Angle-Resolved Electron Yield Covariance
See `notebooks/202411AngCovMRCO.ipynb` for step-by-step procedure.

### 3.2 FZPxMRCO
This is Application 2 replicated over multiple ToF spectrometers. Also see `notebooks/202411AngCovMRCO.ipynb` for detailed procedure.

# License
We are beginning with the BSD-2 lisence but this is an open discussion between code authors, SLAC management, and DOE program managers along the funding line for the project.  




