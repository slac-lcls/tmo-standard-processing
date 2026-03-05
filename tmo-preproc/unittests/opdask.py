import unittest
import numpy as np
import h5py
import sys
import os

# Add the path for opadd_dask if necessary.
dask_op_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, dask_op_path)
import opadd_dask  # Make sure this module is accessible.

def relerr(a, b):
    return np.linalg.norm(a - b) / np.linalg.norm(a)

class TestOpAddDask(unittest.TestCase):
    def test_opadd_results(self):
        # Define the input configuration.
        opconfig = {
            'keymap': {'A': 'fzp',},
            'regnames': ['A', 'AtA']
        }
        postproc_funcs = {'A': None}
        
        # Use the provided HDF5 file path.
        # Update this path if necessary to point to your test data.
        h5Fname = "/sdf/data/lcls/ds/tmo/tmol1030922/scratch/op/opdadebug.h5"
        
        # Run the opadd_dask function.
        res2 = opadd_dask.opadd_dask(
            opconfig=opconfig,
            h5Fname=h5Fname,
            timestamps=None,
            postproc_funcs=postproc_funcs,
            chunk_size=10000
        )
        
        # Open the expected output file.
        with h5py.File(h5Fname, 'r') as fh:
            a_manual = fh["fzp"][...]
        
        # Compute expected results.
        ata_manual = (a_manual.T @ a_manual) / a_manual.shape[0]
        a_manual_mean = a_manual.mean(0)
        
        # Test that AtA is close enough.
        self.assertTrue(
            np.allclose(ata_manual, res2[0]["AtA"]),
            msg=f"AtA not matching expected result. Relative error = {relerr(ata_manual, res2[0]['AtA'])}"
        )
        
        # Test that A is computed correctly.
        self.assertTrue(
            np.allclose(a_manual_mean, res2[0]["A"]),
            msg="A (mean) not matching expected result."
        )

if __name__ == '__main__':
    unittest.main()
