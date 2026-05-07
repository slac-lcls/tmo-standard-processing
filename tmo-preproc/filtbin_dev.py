import numpy as np
import os
import sys
import h5py

sys.path.append(
    os.path.join(
        os.path.dirname(__file__),
          "..")
          )

from tmo_utils.utils import val2s

def type_processing(val):
    key = val[0]
    ind = 1

    if val[ind] == 'value':
            typ = lambda x: x
            ind += 1

    elif val[ind] == 'mean':
        if type(val[ind+1]) != type(slice(None)):
            print(f'No slicing specified for {key} mean valer. Defaulting to slice(None)')
            slicer_obj = slice(None)
            ind += 1
        else:
            slicer_obj = val[ind+1]
            ind += 2

        typ = lambda x: np.mean(x[slicer_obj])

    elif val[ind] == 'com':
        if type(val[ind+1]) != type(slice(None)):
            print(f'No slicing specified for {key} com valer. Defaulting to slice(None)')
            slicer_obj = slice(None)
            ind += 1
        else:
            slicer_obj = val[ind+1]
            ind += 2

        if slicer_obj == slice(None):
            typ = lambda x: np.average(np.arange(len(x)), weights=x[slicer_obj])
        else:
            typ = lambda x: np.average(np.arange(slicer_obj.start, slicer_obj.stop, slicer_obj.step), weights=x[slicer_obj])+slicer_obj.start

    elif val[ind] == 'sum':
        if type(val[ind+1]) != type(slice(None)):
            print(f'No slicing specified for {key} sum valer. Defaulting to slice(None)')
            slicer_obj = slice(None)
            ind += 1
        else:
            slicer_obj = val[ind+1]
            ind += 2

        typ = lambda x: np.sum(x[slicer_obj])

    elif val[ind] == 'max':
        if type(val[ind+1]) != type(slice(None)):
            print(f'No slicing specified for {key} max valer. Defaulting to slice(None)')
            slicer_obj = slice(None)
            ind += 1
        else:
            slicer_obj = val[ind+1]
            ind += 2

        typ = lambda x: np.max(x[slicer_obj])

    elif val[ind] == 'argmax':
        if type(val[ind+1]) != type(slice(None)):
            print(f'No slicing specified for {key} argmax valer. Defaulting to slice(None)')
            slicer_obj = slice(None)
            ind += 1
        else:
            slicer_obj = val[ind+1]
            ind += 2

        if slicer_obj == slice(None):
            typ = lambda x: np.argmax(x[slicer_obj])
        else:
            typ = lambda x: np.argmax(x[slicer_obj])+slicer_obj.start

    #Add new type processing here
    
    elif type(val[ind]) == type(lambda x: x):
        typ = val[ind]
        ind += 1
    else:
        raise KeyError(f'{val[ind]} at index {ind} is not a recognized term')
    
    return typ, ind


def filter_parser(filters):
    filtmap = {}

    for filt in filters:
        key = filt[0]

        #Type Procesing
        typ, ind = type_processing(filt)

        #Comparison processing

        if filt[ind] == '=':
            comp = lambda x: typ(x) == filt[ind +1]
        elif filt[ind] == '>':
            comp = lambda x: typ(x) > filt[ind +1]
        elif filt[ind] == '<':
            comp = lambda x: typ(x) < filt[ind +1]
        elif filt[ind] == '>=':
            comp = lambda x: typ(x) >= filt[ind +1]
        elif filt[ind] == '<=':
            comp = lambda x: typ(x) <= filt[ind +1]
        elif filt[ind] == 'in_range':
            comp = lambda x: (typ(x) >= filt[ind+1][0]) and (typ(x) <= filt[ind+1][1])
        elif filt[ind] == 'in_list':
            comp = lambda x: typ(x) in filt[ind+1]

        #Add new comparisons here
        
        elif type(filt[ind]) == type(lambda x: x):
            comp = filt[ind](typ(x))
        else:
            raise KeyError(f'{filt[ind]} at index {ind} is not a recognized term')
                
        filtmap.update({key: comp})

    return filtmap

def bin_parser(bins):
    binmap = {}
    bin_values = []
    bin_lens = []

    for bin in bins:
        key = bin[0]

        #Type Processing
        typ, ind = type_processing(bin)

        #Bin Processing

        if type(bin[ind]) == type(tuple()):
            #check for the hsd flag to automatically parse and convert to time of flight in s
            if 'hsd' in bin[ind]:
                bin_parm = (val2s(bin[ind][0]), val2s(bin[ind][1]), bin[ind][2])
            else:
                bin_parm = bin[ind]

            bins = np.linspace(bin_parm[0], bin_parm[1],bin_parm[2]+1)

        #Bin the data using hand selected bins
        elif type(bin[ind]) == type(np.array([])):
            bins = bin[ind]

        #Quantile it
        elif (type(bin[ind]) == type('')) and (bin[ind] == 'quantile'):
            raise NotImplementedError('need to do this...')

        binidx = lambda x: np.digitize(typ(x), bins)
        binidx = lambda x: binidx(x) if (x >= 0) and (x < len(bins)) else None

        binmap.update({key : binidx})
        bin_values.append(bins)
        bin_lens.append(len(bins)-1)

    return binmap, bin_values, bin_lens
        
