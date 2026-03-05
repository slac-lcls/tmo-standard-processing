# ----------------------------------------------------------------
#        MRCO Tabulation Preprocessing Configuration File
# ----------------------------------------------------------------

import numpy as np


# Arguments to pass to psana datasource
live_mode = False
PS_SRV_NODES = 5
PS_EB_NODES = 12
batch_size = 1000

data_version = 'V_troubleshoot' # changeme

# FZP parameters
record_fzp = False
perform_fzp_cc_q = False

# Hit finding parameters for scipy.signal.find_peaks

record_hsd_hf_diagnostics = True
record_hsd_wavefoms = False # ABSOLUTELY do not set to True for large runs

hsd_slct = np.linspace(0,360-360/16,16,dtype=int).tolist()

# set up event sequencing
# ~ list of tuples:
# ("small-data dictionary entry", True sequence)
