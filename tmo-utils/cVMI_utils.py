import numpy as np
import h5py

def save_dict_to_h5(h5_path, path_in_h5, dictionary, replace = True):
    """
    Write key-value pairs from a dictionary into an HDF5 group.

    Parameters
    ----------
    h5_path : str or Path
        Path to the target HDF5 file on disk.
    path_in_h5 : str
        Internal group path inside the HDF5 file (e.g., 'group/subgroup').
    dictionary : dict
        Dictionary of datasets or attributes to store in the HDF5 file.
    replace : bool, optional
        If True, clears the entire HDF5 group at `path_in_h5` prior to 
        writing. If False, performs an update—overwriting matching keys while 
        preserving existing untouched keys. Default is True.
    """
    with h5py.File(h5_path,"r+") as f:
        if replace:
            if path_in_h5 in f:
                del f[path_in_h5]
        for key,value in dictionary.items():
            p = f"{path_in_h5}/{key}"
            if p in f:
                del f[p]
            f[p] = value
def load_dict_from_h5(h5_path, path_in_h5):
    """
    Load key-value pairs from an HDF5 group into a Python dictionary.

    Parameters
    ----------
    h5_path : str or Path
        Path to the target HDF5 file on disk.
    path_in_h5 : str
        Internal group path inside the HDF5 file (e.g., 'group/subgroup')
        from which datasets will be read.

    Returns
    -------
    loaded : dict
        A dictionary containing the dataset names as keys and their 
        corresponding extracted values (NumPy arrays, scalars, strings, 
        or raw bytes). Byte strings are decoded to UTF-8 strings where 
        possible; otherwise, raw bytes are preserved.

    Examples
    --------
    >>> data = load_dict_from_h5('experiment_data.h5', 'results/run_1')
    >>> print(data.keys())
    dict_keys(['timestamps', 'measurements', 'notes'])
    """
    loaded = {}
    with h5py.File(h5_path,"r") as f:
        ds = f[path_in_h5]
        for key in ds.keys():
            value = ds[key][()]
            if isinstance(value, (bytes, np.bytes_)):
                try:
                    value = value.decode('utf-8')
                except UnicodeDecodeError:
                    value = bytes(value)
            loaded[key] = value
    return loaded