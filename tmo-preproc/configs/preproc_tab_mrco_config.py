# ----------------------------------------------------------------
#        MBES Tabulation Preprocessing Configuration File
# ----------------------------------------------------------------

#-----Modify output-----
data_version = 'msc_2' # changeme

# FZP parameters
record_fzp = False
perform_fzp_cc_q = True

#HF param
record_hsd_waveforms = False

#wav8 parameters
record_wav8 = False
record_wav8_waveforms = False
wav8_hsd_slct = [0,2]

#ATM Rc recording
record_atmRc = True

#Two pulse two color setup
#Set to true if you want the (x)gmd_e values printed and/or the tptc correction done
perform_tptc_calc = False



det_slct = [("hsd_padded",False),
            ("evr",True),
            ("xgmd_energy",False),
            ("gmd_energy",False),
            ("dest",False),
            ("imtt",True),
            ("fzp",False)]

#
#-----Set Hit Finding parameters-----
hsd_slct = [0,22,45,67,90,112,135,157,180,202,225,247,270,292,315,337]

#ROI to sum over and place in a separate key
#Give in seconds
hsd_roi = (0.367e-6, 0.567e-6)

#Batch size for SmallData
batch_size = 100

