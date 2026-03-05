# Signal Processing in ATMAnalyzer
* Input: Single-shot 1D image $I(x)$.
* Rolling-average 1D image over background (=IR on && (mistimed || x-ray off)) shots $\overline{I}^0(x)$.
* * $\overline{\cdot}^0$ represents rolling-average over background shots.
  * Cached as attribute `__bg` in `class ATMAnalyzer`.
* <span style="color:cornflowerblue">Single-shot reflectivity contrast (raw) $R_c(x) = I(x) / \overline{I}^0(x)$, e.g. blue trace below. </span>
* Smoothened single-shot reflectivity contrast $\tilde{R}_c(x) = G[R_c;\sigma](x)$, e.g. black dashed trace below.
* * $G[\cdot; \sigma]$ represents convolution with a gaussian function with std of $\sigma$.
* Edge-finder identifies the maximum of <span style="color:darkorange"> the error signal = $\frac{+d}{dx}\tilde{R}_c$ or $\frac{-d}{dx}\tilde{R}_c$, for rising or falling edge, respectively, e.g. orange trace below </span>.
* * Position $p = \arg\max \frac{d}{dx}\tilde{R}_c(x)$
  * Height $h=\text{peak2peak}_{|x-p|<5\sigma}~\tilde{R}_c(x)$ 
* Square of noise profile, rolling-averaging over background shots:
  $$n^2(x) = \overline{G[({R}_c(x)-\tilde{R}_c(x))^2;\sigma/2]}^0$$
* * Cached as attribute `__noise_meansq_x` in `class ATMAnalyzer`.
* <span style="color:darkgreen"> Noise profile $n(x) = \sqrt{n^2(x)}$. The final state of $n(x)$ is saved in the h5 table, so in the [Workflow](#Step-2:-Visualize-Statistics-of-the-Edge) below, the final $n(x)$ is plotted as the green dashed in the edge-hist.jpg plot</span>.
* Output: $p, h$, and snr = $h / n(p)$

| Example from April 10 | Examples of Single-shot Edge-finding in X10096:r46 | edge-hist.jpg of X10096:r46  |
|---|---|---|
|![](../figures/atmss_demo.png) |![](../figures/atm_figs/check-edge_X10096r46.jpg) | ![](../figures/atm_figs/edge-hist_X10096r46.png)|

# ATM Post-Analysis Workflow
* Why:
* * To Visualize the statistics of the ATM edge-finding results
  * To potentially Refine the edge-finding analysis performed in the H5 tabulation preprocessing.
* What:
* 1. Compare the statistics of edge SNR between mistimed shots and cotimed shots. 
  2. Visualize the distribution of edge position and height, and separately edge SNR
  3. If Redo the edge-finding with the reflectivity contrast traces saved, Visually check the edge-finding quality
* How: See procedures as follows


## Step 1:
1. Set `EXPNAME` in script `vis_edgestats.py` to the current beamtime.
2. Create folder `[path-to-EXP]/results/postatm`

## Step 2: Visualize Statistics of the Edge
```bash
python vis_edgestats.py <runnumber> <suffix>
```
example:
```bash
python vis_edgestats.py 236 _v2
```
Output is a couple figures saved to path `OUTDIR` defined in the script, e.g. `/sdf/data/lcls/ds/tmo/tmol1030922/results/postatm/r236_v2vis`.

### edge-hist.jpg
Histogram of edge position and height, for shots whose SNR>threshold. This threshold = max(purple_threshold_in_edgHNR.jpg, 1), see [edgHNR.jpg](#edgHNR.jpg)
* Top is (position, height) 2D historgram
* Middle is position histogram
* Bottom has lines
* * blue is the raw running avg of mistimed (aka background)
  * green is the noise level at each pixel
  * grey horizontal is the threshold: if the IRonly is no higher than the grey beyond a certain pixel, then the segment from that pixel to the detector edge is ignored in edge-finding
  * grey verticals are the ROI of edge-finding
  * black is the baseline slightly lower than the dark (IR-free, x-ray free) image. This is controlled by the `dark_baseline` argument in creating the ATM analyzer, and it is saved in the h5 file as dataset "ATMdesc/dark".
* Red shades are the defect regions specified to the ATMAnalyzer. In the presence of defect region(s), the ATM analyzer has taken the following steps
* 1. A two-point linear interpolation across each defect region. yvalues = gaussian_blurred(reflectivity contrast) at the two boundaries of the defect region.
  2. Replace the **raw** reflectivity contrast (Rc) with these linear interpolations.
  3. Calculate the smoothened derivative with the usual analysis

### edgp_lxt.jpg
Position vs LXT in a calibration scan. Note this plot is only generated for runs with LXT scan (not lxt_ttc).

**What's good**: Edge position moves with the LXT scan, and the spread of edge positions is narrow.
| C001:r137, great | X10096:r46, pretty good |
|---|---|
| ![](../figures/atm_figs/edgp-lxt_C001r137.jpg) | ![](../figures/atm_figs/edgp-lxt_X10096r46.jpg) |



### edgHNR.jpg
Historgram of height-to-noise ratio (SNR) = edge_height / noise_profile(edge_pos).
The noise_profile is rolling-rms of the (raw - gaussian_blurred) difference, over the background shots = mistimed or x-ray off shots.

* Upper panel: histogram of SNR
* * Background shots (red)
  * Cotimed shots (blue)
  * Auto-detected threshold (purple), per the max(TPR*TNR) rule
* Bottom panel: Receiver Operating Characteristic
* * horizontal = False-Positive-Rate (FPR)
  * vertical = True-Positive-Rate (TPR)
  * purple cross = recommended threshold, accoring to the max(TPR*TNR) rule

**What's good**: The cotimed shots have significantly higher edge SNR than the background shots. 

| C001:r137 | X10096:r46 | L10437:r236 |
|---|---|---|
| ![](../figures/atm_figs/edgHNR_C001r137.jpg) | ![](../figures/atm_figs/edgHNR_X10096r46.jpg) | ![](../figures/atm_figs/edgHNR_L10437r236.jpg) |
| Superior. The cotimed shots (blue histogram) are well distinguished from the background shots (red histogram). Meanwhile, AUC>0.9 . | Pretty good. The blue histogram is clearly bimodal, with the low-SNR peak overlapping red. Meanwhile, AUC > 0.8| Acceptable. The blue has a side-bump on the high-SNR side, but the bump is not clearly separated from the low-SNR peak. AUC > 0.6 . |

#### Tweaking Configurational Params in ATMAnalyzer
Goal: Maximize Area-Under-Curve of ROC
Parameters that can be tuned:
* Sigma of Gaussian blurring 
* * The scale of Gaussian blurring (controlled by `ATMcfg["gauss_sgm"]`) affects the SNR. As sigma increases from 0, the highest-frequency noise in the reflectivity contrast gets smoothened out the first, which increases SNR. 
But if sigma is too large, larger than the scale of the step, then the Step height is diminished by the blurring, which decreases SNR. 
* Rate of Rolling Averaging `roll_rate`
* * The background becomes noisier but updated faster when this rolling rate is higher.
* Relative Thresholding `ROI_IRcutoff`
* * Controls the threshold for IR intensity, below which the background IR illumination is considered insufficient. This parameter is the quantile of the threshold relative to the minimum and maximum of the background: 0 for minimum, 1 for maximum. This parameter only affects the ROI of the edge-finder.
* Defect regions `dead_roi`
* * Typical symptom of a defect region is the presence of sharp peaks near a pixel where the IR background is spiriously low or high.

### edgH-SNR.jpg (To-be-deprecated, replaced with edgHNR.jpg)
Historgram of edge height, with height-to-noise ratio (SNR) reported in text.
Noise of the reflectivity contrast is position dependent, typically higher at pixels where the IR is weak. 
SNR = edge height / noise at the found edge-position.
* blue is historgram of all shots
* * %(edgeH>sigma) reports the Proportion of height>noise shots
  * Mean SNR reported is for all shots
* orange is the shots survived the filter. One criterion in the filter is SNR>1
* * Mean SNR reported is for the survived shots


### Check-edge-finding.jpg
Single-shot quality visual check. This is only generated when the single-shot reflectivity contrast traces are saved, which is controlled by the `record_atmRc` flag in `mrco_preproc_tab.py`
* blue is raw reflectivity contrast = cotimed / mistimed
* black is the gaussian blur of blue
* orange is the derivative of blue, aka error signal
* grey marks the detected edge position
* red marks the peak in the orange, and the slope

The shots in the image are all SNR>purple_threshold. Additionally, they are equally spaced in the ranking of edge position.
By default, 10 shots are presented in this image, then their rankings are 1/20xN, 3/20xN, ..., 19/20xN, where N is the number of SNR>purple_threshold shots. This gives a semi-quantitative idea of the proportion of the shots in a range of positions.


### drift-wMA.jpg and jitter-hist-wMA.jpg
These plots are only made when single-shot datetime is saved (controlled by variable `record_datetime` in `mrco_preproc_tab.py`), to analyze the temporal stability of the edge position. 

**Make sure** the global var `PS2PX_CALIBdct` in `vis_edgestats.py` is loading from the **up-to-date** yaml file that saves the calibration factor.

## Optional Step 2: Redo the edge-finding with the reflectivity contrast traces saved
Choose A **or** B below
### A. Alternate and then Run `mrco_preproc_tab.py`
1. Find a **separate copy** of the tmo-preproc repo, main branch, separate from the production copy (by default `[path-to-EXP]/results/tmo-preproc`). 
2. Open `mrco_preproc_tab.py`, **CHANGE** the `version` tag to differentiate from the in-production version
4. Set
   ```python
   record_atm = True
   record_atmRc= True
   ```
5. Set `False` to the `record_*` flags for other spectrometers, e.g.
   ```python
   record_mrco_hsd = False
   ```
6. Open `mrco_preproc_tab_backend.sh`, change the `ntasks-per-node` and `nodes` if necessary. This is because (1) bypassing mrco HSD significantly reduces the computation resources needed and (2) requesting too many nodes (>10) may lead to a long pending time. Below is a recommended configuration:
   ```bash
   #SBATCH --ntasks-per-node=32
   #SBATCH --nodes=4
   ```
8. Run
   ```console
   sbatch mrco_preproc_tab_backend.sh [runnum]
   ```

### B. Run `tabATM_V3.py` to Tabulate Only ATM Results
This `tabATM_V3.py` is only a working example that demonstrates how to tabulate ATM results and output in a structure that is compatible with the standard H5 tabulation procedure. It is not maintained. To tabulate in this way, it is necessary to understand what's going on in `tabATM_V3.py`, and then:
1. Check that Lines23-55 of `tabATM_V3.py`  is what you want.
2. Run
   ```console
   sbatch tabATM.sh [runnum]
   ```

## Optional Step 3: Update the Proprocessing H5 Table with the Refined Results
This step is only applicable if the Optional Step 2 has been carried out.
1. Make sure the following global variables match your need.
2. * `EFRESPATH`: The folder where the output from Step 2 is stored
   * `SUF`: suffix in the file
   * `TAB_VERSION`: The version of the target H5 table to be added with new data sets
3. 
```bash
python merge_into_tab.py <runnumber>
```

What's done inside `merge_into_tab.py`:
1. Read the outcome of post-analysis (Step 1) for edge position, height
2. Read or calculate the SNR, see function check_edgehSNR
3. Sort the post-analysis results by timestamp, into the same ordering as the pre-processing H5 Table
5. Save the post-analyzed (position, height, snr) into the target H5 Table as new datasets: `atm_epos{SUF}`, `atm_eh{SUF}`, `atm_esnr{SUF}`.
