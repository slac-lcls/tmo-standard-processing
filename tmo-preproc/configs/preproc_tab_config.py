# ----------------------------------------------------------------
#        MBES Tabulation Preprocessing Configuration File
# ----------------------------------------------------------------

#-----Modify output-----
data_version = 'vjtw' # changeme

# FZP parameters
record_fzp = False
perform_fzp_cc_q = False

#HF param
record_hsd_waveforms = False

#Two pulse two color setup
#Set to true if you want the (x)gmd_e values printed and/or the tptc correction done
perform_tptc_calc = False

#-----Set Hit Finding parameters-----
hsd_slct = [0,1] 

#ROI to sum over and place in a separate key
#Give in seconds
hsd_roi = (0.367e-6, 0.567e-6)

# set up event sequencing
# ~ list of tuples:
# ("small-data dictionary entry", True sequence)
