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
    with h5py.File(h5_path,"a") as f:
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

def scale_imgs(img1,img2,edge_mask, ph_mask,save_scale = False):
    """
    Linearly scale the intensity of `img2` to match `img1`.

    Fits a linear mapping ($y = ax + b$) to match the mean background (edge)
    and signal (ph) region intensities of `img2` to `img1`.

    Parameters
    ----------
    img1 : numpy.ndarray
        Reference image target for intensity scaling ("goose").
    img2 : numpy.ndarray
        Source image to be scaled ("full").
    edge_mask : numpy.ndarray of bool
        Boolean mask identifying the background edge region across the momentum axes.
    ph_mask : numpy.ndarray of bool
        Boolean mask identifying the electron signal region across the momentum axes.
    save_scale : bool, optional
        If True, returns the calculated slope (`a`) and intercept (`b`) along with
        the images. Default is False.

    Returns
    -------
    img1 : numpy.ndarray
        Original reference image.
    img2_scaled : numpy.ndarray
        Linearly scaled version of `img2` matching `img1` intensity.
    a : float, optional
        Scaling factor (slope) from the linear fit. Returned only if `save_scale=True`.
    b : float, optional
        Offset parameter (intercept) from the linear fit. Returned only if `save_scale=True`.
    """
    
    edge_sum_full = img2[edge_mask,:].mean(axis=1).mean(axis=0)
    ph_sum_full = img2[ph_mask,:].mean(axis=1).mean(axis=0)
    edge_sum_goose = img1[edge_mask,:].mean(axis=1).mean(axis=0)
    ph_sum_goose = img1[ph_mask,:].mean(axis=1).mean(axis=0)
    
    x_i = np.array([edge_sum_full, ph_sum_full])
    y_i = np.array([edge_sum_goose, ph_sum_goose])  # goose is global
    
    A = np.vstack([x_i, np.ones_like(x_i)]).T
    a, b = np.linalg.lstsq(A, y_i, rcond=None)[0]
        
    img2_scaled = a[ None, None] * img2 + b[ None, None]
    if save_scale:
        return img1,img2_scaled,a,b
    else:
        return img1,img2_scaled