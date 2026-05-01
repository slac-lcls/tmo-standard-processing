# ----------------------------------------------------------------
#        MBES Tabulation Preprocessing Configuration File
# ----------------------------------------------------------------

#-----Modify output-----
suffix = 'mrco' # changeme

# FZP parameters
record_fzp = True
perform_fzp_cc_q = True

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



det_slct = [("mrco_raw",True),
            ("ccm0_raw",True),
            ("evr",True),
            ("xgmd_energy",True),
            ("gmd_energy",True),
            ("dest",True),
            ("imtt",False),
            ("fzp",False)]

#
#-----Set Hit Finding parameters-----

#ROI to sum over and place in a separate key
#Give in seconds
hsd_roi = (0.367e-6, 0.567e-6)

#Batch size for SmallData
batch_size = 100

