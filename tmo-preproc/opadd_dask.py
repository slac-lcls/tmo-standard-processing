##########################################################
# Module performs inner product multiplication of detector
# information for correlation analysis using Dask.
##########################################################

import dask
import dask.array as da
from distributed import LocalCluster, Client
from dask_jobqueue import SLURMCluster
from dask import delayed
import h5py
import numpy as np

@dask.delayed
def read_h5_chunk(file_path, dataset_name, start, end, timestamps):
    with h5py.File(file_path, 'r') as f:
        if timestamps is None:
            datchunk = f[dataset_name][start:end]
        else:
            t = f["timestamp"]
            load_idx = np.where(np.isin(t, timestamps[start:end]))[0]
            datchunk = f[dataset_name][load_idx]

        return datchunk

def parallel_load_h5(file_path, dataset_name, chunk_size, timestamps=None):
    """
    Load an HDF5 dataset in parallel using Dask.

    This function reads a dataset from an HDF5 file in parallel by dividing it into
    chunks and processing each chunk as a delayed task. The chunks are then
    concatenated into a single Dask array for further processing.

    Parameters:
    ----------
    file_path : str
        Path to the HDF5 file containing the dataset.
    dataset_name : str
        Name of the dataset within the HDF5 file to be loaded.
    timestamps : list | np.array
        List of timestamps to look up. Leave as [] if not filtering with timestamps.
    chunk_size : int
        Number of rows to read in each chunk.

    Returns:
    -------
    dask.array.Array
        Dask array containing the concatenated chunks of the dataset.
    """

    with h5py.File(file_path, 'r') as f:
        total_size = f[dataset_name].shape[0]
        data_shape = f[dataset_name].shape[1:]
        # When len(data_shape)<=1, the line above results in data_shape=()
        dtype = f[dataset_name].dtype

    if timestamps is not None:
        total_size = len(timestamps)

    # Compute all chunks and concatenate the results
    chunks = []
    for i in range(0, total_size, chunk_size):
        end = min(i+chunk_size, total_size)
        dlayed_chunk = read_h5_chunk(file_path, dataset_name, i, end, timestamps)
        chunk = da.from_delayed(dlayed_chunk, shape=(end-i,)+data_shape, dtype=dtype)
        chunks.append(chunk)

    # Concatenate all chunks into a single Dask array
    return da.concatenate(chunks, axis=0)

def opconfig_cons(opconfig: dict):
    for nm in opconfig['regnames']:
        if len(nm)==1:
            if nm not in opconfig['keymap']:
                raise Exception(f"{nm} not in opconfig['keymap'].")
        elif len(nm)==3:
            if nm[1]!='t':
                raise Exception(f"{nm} in invalid format. Format must be 'XtY' for outer products")
            if nm[0] not in opconfig['keymap']:
                raise Exception(f"{nm} not in opconfig data keys.")
            if nm[2] not in opconfig['keymap']:
                raise Exception(f"{nm} not in opconfig data keys.")
        else:
            raise Exception(f"{nm} in invalid format. Format must be 'XtY' for outer products or 'X' for detector averages.")


def opadd_dask(opconfig=None, h5Fname=None, bin_func=None,
               bin_edges=None, postproc_funcs=None, timestamps=None, chunk_size=10000):

    """
    Perform parallelized inner product on data loaded via HDF5 datasets using Dask.

    Requires client to already be instantiated.

    Parameters:
    ----------
    opconfig : dict
        Configuration dictionary specifying the operations to be performed. It should
        include the keys 'regnames' (list of region names) and 'keymap' (mapping of data
        keys to dataset names in the HDF5 file).
    h5Fname : str
        Path to the HDF5 file containing the datasets to be processed.
    bin_func : callable
        Function to apply to the processed data to calculate the binning quantity.
    bin_edges : array-like
        Edges of the bins to be used for binning the data.
    postproc_funcs : dict
        Dictionary of post-processing functions to apply to the loaded data. The keys
        should correspond to the keys in 'opconfig['keymap']'.
    timestamps : list | np.array
        List of timestamps to look up. The default is None, i.e. no filtering with timestamps.
    chunk_size : int, optional
        Size of the chunks to use when loading data from the HDF5 file. Default is 10000.
    """

    if opconfig is None: raise Exception("opconfig must be specified and cannot be None.")
    if h5Fname is None: raise Exception("h5Fname must be specified and cannot be None.")
    # if bin_func is None: raise Exception("bin_func must be specified and cannot be None.")
    # if bin_edges is None: raise Exception("bin_edges must be specified and cannot be None.")
    if postproc_funcs is None: raise Exception("postproc_funcs must be specified and cannot be None.")

    if ((bin_func is None) ^ (bin_edges is None)):
        raise Exception("If using dask binning, binedges and bin_func must be defined. Otherwise, both should be none.")

    # Check consistency in opconfig['regnames'] with given data names
    opconfig_cons(opconfig)

    data, proc_data = {}, {}
    for key in opconfig['keymap'].keys():
        data[key] = parallel_load_h5(h5Fname, opconfig['keymap'][key], chunk_size, timestamps)
        if postproc_funcs.get(key, None) is None:
            proc_data[key] = data[key]
        else:
            proc_data[key] = postproc_funcs[key](data[key])

    out_prod = {}
    if bin_func is not None and bin_edges is not None:
        print('Using bin_func and bin_edges to perform binning...')

        bin_data = bin_func(proc_data)
        bin_idx = np.digitize(bin_data, bin_edges)
        # nshots = [sum(bin_idx==i+1) for i in range(len(bin_edges)-1)]
        for i in range(len(bin_edges)-1):
            idx = np.squeeze(i+1 == bin_idx)
            nshot = np.sum(idx)
            for nm in opconfig['regnames']:
                if len(nm)==1:
                    out_prod[f"{nm} b{[i]}"] = da.mean(proc_data[nm][idx], axis=0)
                elif len(nm)==3:
                    tmp = da.dot(proc_data[nm[0]][idx].T, proc_data[nm[2]][idx])
                    out_prod[f"{nm} b{[i]}"] = da.true_divide(tmp, nshot)

        res = dask.compute(out_prod)
        return res
    # The binning mode will be returned earlier than this line,
    # so the rest are all binning-free
    if timestamps is not None:
        print('Calculating outer product for given timestamps...')
    else:
        print('Calculating outer product for all the shots in the file...')

    for nm in opconfig['regnames']:
        if len(nm)==1:
            out_prod[nm] = da.mean(proc_data[nm], axis=0)
        if len(nm)==3:
            out_prod[nm] = da.true_divide(da.dot(proc_data[nm[0]].T, proc_data[nm[2]]), proc_data[nm[0]].shape[0])
    res = dask.compute(out_prod)
    return res
