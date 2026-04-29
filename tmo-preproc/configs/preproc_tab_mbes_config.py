# ----------------------------------------------------------------
#        MBES Tabulation Preprocessing Configuration File
# ----------------------------------------------------------------

#-----Modify output-----
suffix = 'mbes' # changeme

# FZP parameters
record_fzp = False
perform_fzp_cc_q = False

#HF param
record_hsd_waveforms = False

#wav8 parameters
record_wav8 = False
record_wav8_waveforms = False
wav8_hsd_slct = [0,2]

#ATM Rc recording
record_atmRc = False

#Two pulse two color setup
#Set to true if you want the (x)gmd_e values printed and/or the tptc correction done
perform_tptc_calc = False

#Detector selection
det_slct = [("hsd_padded",False),
            ("evr",True),
            ("xgmd_energy",True),
            ("gmd_energy",True),
            ("dest",False),
            ("imtt",False),
            ("fzp",False)]

#
#-----Set Hit Finding parameters-----
hsd_slct = [0,1]

#ROI to sum over and place in a separate key
#Give in seconds
hsd_roi = (0.367e-6, 0.567e-6)

#Batch size for SmallData
batch_size = 100

#OP Tabulation
perform_op_tabulation = False
op_suffix = 'smita_cross_percentile_q10'
frac_tab = 50 #fraction of shots to write: 1 in frac_tab shots are written