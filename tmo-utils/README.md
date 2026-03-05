![logo](./logos/SLAC-lab-hires.png)
# Draft Template for SLAC repositories

This is a proposed template for SLAC software development.
We hope that this template can be used to encourage best practices in both code organization and SLAC/Stanford collaboration compliance.
The default state is set to 'private' but we are encouraging open sharing of DOE funded developments with funding attribution and potentially hosting at [OSTI DOE-CODE](https://www.osti.gov/doecode/).

# Outer Product Accumulator
The module `OutProdStreamer` defined in `src/outprod.py` accumulates the outer product between multidim quantities over large amount of shots.
Detailed docstrings are in the definition of the class:
```python
print(OutProdStreamer.__doc__)
```
## Quick-Start
### Name Quantities of Interest
Briefly, each single-shot quantity is represented with a single capital letter, as specified in `config["keymap"]`.
Using these abstract names, the desired cumulant quantities are listed in `config["regnames"]`, with lower-case "t" and "c" specifying outer-product and covariance, respectively.
An example is in `unittests/test_op.py`, where `"A"` and `"B"` represent the FZP spectrum and the 11th channel of the HSD, respectively.
The `"AtB"` in the `config["regnames"]` requests the outer product `A.T @ B / Nshot`, and the `"cAB"` requests the covariance `Cov[A,B]`.
### Add a Single Shot
Use method:`run(self, evt_data:dict)` to pass single-shot data `evt_data` to the streamer. `evt_data.keys()` must cover the values of `config["keymap"]`.
### Output
The outcome is output with method:`output(self) -> dict`, where the keys are the names of requested quantities along with the total Nshot "Ntot".  **Note** the outer products in the output dictionary have been normalized by the total Nshot. d

# Lisence

We are beginning with the BSD-2 lisence but this is an open discussion between code authors, SLAC management, and DOE program managers along the funding line for the project.
