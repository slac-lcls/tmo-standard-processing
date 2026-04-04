# develop a keymap : give a list of hsd channels, what you want the op of, return the keymap dictionary in the way we're used to ...


opconfig = {"keymap":{'A':'fzp','H':'wav8_2','I':'gmd','J':'xgmd','K':'hsd_0','L':'hsd_22','M':'hsd_45','N':'hsd_67','O':'hsd_90','P':'hsd_112','Q':'hsd_135',
                      'R':'hsd_157','S':'hsd_180','T':'hsd_202','U':'hsd_225','V':'hsd_247','W':'hsd_270','X':'hsd_292','Y':'hsd_315','Z':'hsd_337'}, 
            #Regnames for Covariance 
            #  "regnames":['I', 'J', 'K', 'L', 'M', 'N', 'O', 'P', 'Q', 'R', 'S', 'T', 'U', 'V', 'W', 'X', 'Y', 'Z',
            #               'ItI', 'ItJ', 'ItK', 'ItL', 'ItM', 'ItN', 'ItO', 'ItP', 'ItQ', 'ItR', 'ItS', 'ItT', 'ItU',
            #                 'ItV', 'ItW', 'ItX', 'ItY', 'ItZ', 'JtJ', 'JtK', 'JtL', 'JtM', 'JtN', 'JtO', 'JtP', 'JtQ',
            #                   'JtR', 'JtS', 'JtT', 'JtU', 'JtV', 'JtW', 'JtX', 'JtY', 'JtZ', 'KtK', 'KtL', 'KtM', 'KtN',
            #                     'KtO', 'KtP', 'KtQ', 'KtR', 'KtS', 'KtT', 'KtU', 'KtV', 'KtW', 'KtX', 'KtY', 'KtZ', 'LtL',
            #                       'LtM', 'LtN', 'LtO', 'LtP', 'LtQ', 'LtR', 'LtS', 'LtT', 'LtU', 'LtV', 'LtW', 'LtX', 'LtY',
            #                         'LtZ', 'MtM', 'MtN', 'MtO', 'MtP', 'MtQ', 'MtR', 'MtS', 'MtT', 'MtU', 'MtV', 'MtW', 'MtX',
            #                           'MtY', 'MtZ', 'NtN', 'NtO', 'NtP', 'NtQ', 'NtR', 'NtS', 'NtT', 'NtU', 'NtV', 'NtW', 'NtX',
            #                             'NtY', 'NtZ', 'OtO', 'OtP', 'OtQ', 'OtR', 'OtS', 'OtT', 'OtU', 'OtV', 'OtW', 'OtX', 'OtY',
            #                               'OtZ', 'PtP', 'PtQ', 'PtR', 'PtS', 'PtT', 'PtU', 'PtV', 'PtW', 'PtX', 'PtY', 'PtZ', 'QtQ',
            #                                 'QtR', 'QtS', 'QtT', 'QtU', 'QtV', 'QtW', 'QtX', 'QtY', 'QtZ', 'RtR', 'RtS', 'RtT', 'RtU',
            #                                   'RtV', 'RtW', 'RtX', 'RtY', 'RtZ', 'StS', 'StT', 'StU', 'StV', 'StW', 'StX', 'StY', 'StZ',
            #                                     'TtT', 'TtU', 'TtV', 'TtW', 'TtX', 'TtY', 'TtZ', 'UtU', 'UtV', 'UtW', 'UtX', 'UtY', 'UtZ',
            #                                       'VtV', 'VtW', 'VtX', 'VtY', 'VtZ', 'WtW', 'WtX', 'WtY', 'WtZ', 'XtX', 'XtY', 'XtZ', 'YtY',
            #                                         'YtZ', 'ZtZ'],
            #Regnames for Spooktroscopy
            "regnames":['A', 'I', 'J', 'K', 'L', 'M', 'N', 'O', 'P', 'Q', 'R', 'S', 'T', 'U', 'V', 'W', 'X', 'Y', 'Z'
                         , 'AtA', 'AtI', 'AtJ', 'AtK', 'AtL', 'AtM', 'AtN', 'AtO', 'AtP', 'AtQ', 'AtR', 'AtS', 'AtT', 'AtU', 'AtV', 'AtW', 'AtX', 'AtY', 'AtZ'
                         , 'ItI', 'JtJ', 'KtK', 'LtL', 'MtM', 'NtN', 'OtO', 'PtP', 'QtQ', 'RtR', 'StS', 'TtT', 'UtU', 'VtV', 'WtW', 'XtX', 'YtY', 'ZtZ'
                         ],
            #Regnames for Scanning
            # "regnames":['H', 'I', 'J', 'K', 'L', 'M', 'N', 'O', 'P', 'Q', 'R', 'S', 'T', 'U', 'V', 'W', 'X', 'Y', 'Z'], 
            "chunk_size":100,
             }

# print(opconfig["keymap"])

from itertools import combinations_with_replacement

from itertools import combinations_with_replacement

def prepare_op_config(detector_slct, hsd_slct, reg_selection, chunk_size=100):
    """
    Prepare operation configuration with keymap and register names.
    
    Args:
        detector_slct: List of detector names
        hsd_slct: List of HSD indices
        reg_selection: List of register specification
        chunk_size: Chunk size for processing
    
    Returns:
        Dict with keymap, regnames (unique), and chunk_size for accumulator
    """
    hsd_keymap = {
        0:'K', 22:'L', 45:'M', 67:'N', 90:'O', 112:'P', 135:'Q', 157:'R',
        180:'S', 202:'T', 225:'U', 247:'V', 270:'W', 292:'X', 315:'Y', 337:'Z'
    }
    
    detector_keymap = {'fzp':'A', 'wav8_2':'H', 'gmd':'I', 'xgmd':'J'}
    
    keymap = {val: key for key, val in detector_keymap.items() if key in detector_slct}
    keymap.update({val: f'hsd_{key}' for key, val in hsd_keymap.items() if key in hsd_slct})
    
    hsd_keymap_flat = [val for key, val in hsd_keymap.items() if key in hsd_slct]
    
    regnames = []
    
    if 'all_detectors' in reg_selection:
        regnames.extend(val for key, val in detector_keymap.items() if key in detector_slct)
        regnames.extend(hsd_keymap_flat)
    
    if 'AtX_all_HSD' in reg_selection:
        for key, val in hsd_keymap.items():
            if key in hsd_slct:
                regnames.append(f'At{val}')
    
    if 'XtY_all_HSD' in reg_selection:
        for combo in combinations_with_replacement(hsd_keymap_flat, 2):
            regnames.append(f'{combo[0]}t{combo[1]}')
    
    # Add tuple items from reg_selection
    for reg in reg_selection:
        if isinstance(reg, tuple):
            regnames.append(f'{reg[0]}t{reg[1]}')
    
    # Remove duplicates while preserving order
    regnames_unique = list(dict.fromkeys(regnames))
    
    return {"keymap": keymap, "regnames": regnames_unique, "chunk_size": chunk_size}


#########

detector_selection = ['fzp','wav8_2','gmd','xgmd']
hsd_slct = [0,22,45,67,90,112,135,157,180,202,225,247,270,292,315,337]

# reg_selection = ['all_detectors','A_t_all_HSD',('A','A')]

reg_selection = ['XtY_all_HSD','all_detectors']
op_config_ = prepare_op_config(detector_selection,hsd_slct,reg_selection)



print(op_config_['regnames'])