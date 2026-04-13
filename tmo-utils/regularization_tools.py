import numpy as np
import time
import scipy.signal as spn

def downbin(matrix_array, Ntot, nbins):
    '''
    Takes an array of matrices and sums adjacent matrices together, weighted by Ntot, until there are nbins final bins

    Inputs:
        matrix_array (np.array): array of matrices to be downbinned e.g., AtA or AtD
        Ntot (np.array): number of counts in each matrix
        nbins (int): number of final bins

    Returns:
        combined_matrix (np.array): downbinned array
        Ntot_db (np.array): downbinned Ntot
    '''

    assert matrix_array.shape[0] % nbins == 0, f'Cannot evenly distribute {matrix_array.shape[0]} matrices into {nbins}'

    Ntot = np.array(np.array_split(Ntot, nbins))

    matrix_temp = np.array(np.array_split(matrix_array, nbins))

    combined_matrix = np.zeros((nbins,*matrix_array.shape[1:]))

    for i in range(nbins):
        temp = np.sum([Ntot[i][j] * matrix_temp[i][j] for j in range(Ntot.shape[1])],0)/np.sum(Ntot[i])

        combined_matrix[i] = temp

    Ntot_db = np.sum(Ntot, 1).astype('int')

    return combined_matrix, Ntot_db

def corr_A_matrix(matrix, axis, fs=1):
    if isinstance(axis, int):
        axis=[axis]
    wns = [[1/2-1/40, 1/2-1e-4]]
    for x in [1/4, 1/8, 1/16, 3/8]:
        wns.append([x-x/20, x+x/20])
    filtered = matrix.copy()
    for wn in wns:
        sos = spn.butter(N=1, Wn=wn, btype='bandstop', output='sos', fs=fs)
        for ax in axis:
            filtered = spn.sosfilt(sos, filtered, axis=ax)
    return filtered

def folds2xval_input(AtAs, AtMs, MtMs, Ntots, k_folds, verbose = False, bandstop=False):
    '''
    Takes the matrices for all bins and converts them to the required form for the XValidation class

    Inputs
        AtAs (np.array): AtA matrices in the form of [[fold 1 op bin 1, fold 2 op bin 1, ...], [fold 1 op bin 2, fold 2 op bin 2, ...], ...]
        AtMs (np.array): AtM matrices (AtB, AtD, &c.) in the same form as above
        MtMs (np.array): MtM matrices (BtB, DtD, &c.) in the same form as above
        Ntots (np.array): Ntot for the matrices in the same form as above
        k_folds (int): Number of folds you want to use for cross validation (must be a factor of the total number of folds generated)
        verbose (bool, optional): prints out times for each step (default is False)

    Returns
        precontracteds (list): List of List (of folds) of tuples ((training, testing)) of dictionaries ({'AtA':, 'AtM':, 'MtM':}) for each bin to plug into the xval class
    '''

    #Check divisibility

    #Check dimensionality of A for bins
    if AtAs.ndim == 4:
        assert AtAs.shape[1] % k_folds == 0, 'Your folds must be a factor of the total number of folds generated!'
        precontracteds = []
        #Generate masks to separate the folds
        if verbose:
            tic_inds = time.time()
        val_inds = np.zeros((k_folds, AtAs.shape[1] // k_folds), dtype='int')
        train_inds = np.zeros((k_folds, AtAs.shape[1] - AtAs.shape[1] // k_folds), dtype='int')
        for fold in range(k_folds):
            for i in range(AtAs.shape[1] // k_folds):
                val_inds[fold][i] = i*k_folds+fold
                train_inds[fold][i*k_folds-i:(i+1)*k_folds-(i+1)] = np.delete(np.arange(i*k_folds,(i+1)*k_folds), fold)
        if verbose:
            print(f'Preparing Indices: {time.time()-tic_inds}')
        for bin in range(AtAs.shape[0]):
            print(f'Starting bin {bin+1} of {AtAs.shape[0]}')
            precontracted = []
            if verbose:
                tic_fold = time.time()
            for fold in range(k_folds):
                if verbose:
                    tic_test = time.time()
                AtA_val, N_val = downbin(AtAs[bin][val_inds[fold]], Ntots[bin][val_inds[fold]], 1)
                AtB_val = downbin(AtMs[bin][val_inds[fold]], Ntots[bin][val_inds[fold]], 1)[0]
                BtB_val = downbin(MtMs[bin][val_inds[fold]], Ntots[bin][val_inds[fold]], 1)[0]
                val = {
                    'AtA': AtA_val[0],
                    'AtB': AtB_val[0],
                    'BtB': BtB_val[0],
                    'N': N_val[0]
                }
                if verbose:
                    print(f'fold {fold+1} of {k_folds} test time: {time.time() - tic_test}')
                    tic_train = time.time()
                AtA_train, N_train = downbin(AtAs[bin][train_inds[fold]], Ntots[bin][train_inds[fold]], 1)
                AtB_train = downbin(AtMs[bin][train_inds[fold]], Ntots[bin][train_inds[fold]], 1)[0]
                BtB_train = downbin(MtMs[bin][train_inds[fold]], Ntots[bin][train_inds[fold]], 1)[0]
                if bandstop:
                    AtA_train = corr_A_matrix(AtA_train, axis=(-2,-1))
                    AtB_train = corr_A_matrix(AtB_train, axis=-2)
                train = {
                    'AtA': AtA_train[0],
                    'AtB': AtB_train[0],
                    'BtB': BtB_train[0],
                    'N': N_train[0]
                }
                if verbose:
                    print(f'fold {fold+1} of {k_folds} train time: {time.time() - tic_train}')
                precontracted.append((train, val))
            if verbose:
                print(f'Time required for GMD bin: {time.time() - tic_fold}')
            precontracteds.append(precontracted)
    elif AtAs.ndim == 3:
        assert AtAs.shape[0] % k_folds == 0, 'Your folds must be a factor of the total number of folds generated!'
        precontracteds = []
        val_inds = np.zeros((k_folds, AtAs.shape[0] // k_folds), dtype='int')
        train_inds = np.zeros((k_folds, AtAs.shape[0] - AtAs.shape[0] // k_folds), dtype='int')
        for fold in range(k_folds):
            for i in range(AtAs.shape[0] // k_folds):
                val_inds[fold][i] = i*k_folds+fold
                train_inds[fold][i*k_folds-i:(i+1)*k_folds-(i+1)] = np.delete(np.arange(i*k_folds,(i+1)*k_folds), fold)
        if verbose:
            print(f'Preparing Indices: {time.time()-tic_inds}')
        for fold in range(k_folds):
            if verbose:
                tic_test = time.time()
            AtA_val, N_val = downbin(AtAs[val_inds[fold]], Ntots[val_inds[fold]], 1)
            AtB_val = downbin(AtMs[val_inds[fold]], Ntots[val_inds[fold]], 1)[0]
            BtB_val = downbin(MtMs[val_inds[fold]], Ntots[val_inds[fold]], 1)[0]
            val = {
                'AtA': AtA_val[0],
                'AtB': AtB_val[0],
                'BtB': BtB_val[0],
                'N': N_val[0]
            }
            if verbose:
                print(f'fold {fold+1} of {k_folds} test time: {time.time() - tic_test}')
                tic_train = time.time()
            AtA_train, N_train = downbin(AtAs[train_inds[fold]], Ntots[train_inds[fold]], 1)
            AtB_train = downbin(AtMs[train_inds[fold]], Ntots[train_inds[fold]], 1)[0]
            BtB_train = downbin(MtMs[train_inds[fold]], Ntots[train_inds[fold]], 1)[0]
            if bandstop:
                AtA_train = corr_A_matrix(AtA_train, axis=(-2,-1))
                AtB_train = corr_A_matrix(AtB_train, axis=-2)
            train = {
                'AtA': AtA_train[0],
                'AtB': AtB_train[0],
                'BtB': BtB_train[0],
                'N': N_train[0]
            }
            if verbose:
                print(f'fold {fold+1} of {k_folds} train time: {time.time() - tic_train}')
            precontracteds.append((train, val))
    else:
        print('Error: Unexpected dimension of AtA')
        return 0

    return precontracteds

def folds2del1_jackknife(full_matrices, fold_matrices, Ntot, Ntot_folds):

    '''
    Takes your matrix arrays and fold arrays and returns the properly subtracted matrices

    Inputs:
        full_matrices (list): a list of your full matrices (keys that are not _folds), example: [AtA, AtD]. Do not include Ntot in here.
        fold_matrices (list): a list of your fold matrices (keys that are _folds), example: [AtA_folds, AtD_folds]. Do not include Ntot_folds in here.
        Ntot (np.array): your full Ntot matrix
        Ntot_folds (np.array): your Ntot_folds matrix

    Returns
        del1_matrices (list): a list of your subtracted matrices in the same order as they were input
    '''

    del1_matrices = []

    #Binning
    if Ntot_folds.ndim == 2:
        for i in range(len(full_matrices)):
            print(f'Starting matrix {i+1} of {len(full_matrices)}')
            del1_matrix = np.zeros_like(fold_matrices[i])
            for j in range(fold_matrices[i].shape[0]): #bins
                for k in range(fold_matrices[i].shape[1]): #folds
                    del1_matrix[j][k] = (full_matrices[i][j]*Ntot[j] - fold_matrices[i][j,k]*Ntot_folds[j,k])/(Ntot[j]-Ntot_folds[j,k])
            del1_matrices.append(del1_matrix)

    #No binning
    elif Ntot_folds.ndim == 1:
        for i in range(len(full_matrices)):
            del1_matrix = np.zeros_like(fold_matrices[i])
            for k in range(fold_matrices[i].shape[0]): #folds
                del1_matrix[k] = (full_matrices[i]*Ntot - fold_matrices[i][k]*Ntot_folds[k])/(Ntot-Ntot_folds[k])
            del1_matrices.append(del1_matrix)

    else:
        print('Error: Unexpected dimension of Ntot_folds')
        return 0

    return del1_matrices

def calcL2fromContracted(Xo, AtA, Bcontracted, trBtB, GtG=None):
    """
    Calculates the residual L2 norm from the contracted tensors. Taken from the Spooktroscopy Package.
    Parameters
    ------
    Xo: ndarray, value of the optimization variable
    AtA: ndarray, AtA matrix
    Bcontracted: ndarray, AtB matrix if G is None, otherwise Bcontracted = AtB @ G
    trBtB: float, constant in the mean square error
    GtG: ndarray, (optional) GtG matrix. If None, it means G=identity
    """
    quad = Xo.T @ AtA @ Xo
    if GtG is None:
        quad = np.trace(quad)
    else:
        quad = np.trace(quad @ GtG)
    lin = -2 * np.trace(Xo.T @ Bcontracted) # This covered the contraction with G
    const = trBtB
    rl2 = (max(quad+lin+const,0))**0.5
    return rl2

class XValidation:
    """
    Class for cross-validation of a solver. Taken from Jun's Spooktroscopy Github.
    """
    def __init__(self, solver_class, datasets, **kwargs):
        """
        Parameters
        ----------
        solver_class: a spook solver class
        datasets: list of tuples, each tuple is (train, val),
                  where train and val are dictionaries containing the precontracted data
        kwargs: keyword arguments to pass to the solver class
        """
        self._spksolvers = []
        for train, val in datasets:
            spk = solver_class(train["AtB"], train["AtA"], "contracted", **kwargs)
            if "BtB" not in train:
                raise KeyError("BtB must be provided in the training contraction results for cross-validation")
            btb = parse_btb(train["BtB"])
            spk.set_btb(btb)
            spk.precontracted = {}
            spk.precontracted["train"] = (train["AtA"], parse_atb(train["AtB"]), btb)
            spk.precontracted["val"]   = (val["AtA"], parse_atb(val["AtB"]), parse_btb(val["BtB"]))
            self._spksolvers.append(spk)
        self._spksolvers = tuple(self._spksolvers)

    def fit(self, lsparse=None, lsmooth=None):
        return tuple(spk.getXopt(lsparse, lsmooth)
                     for spk in self._spksolvers)

    def calc_residual(self, hyperparams, dset='val', avg=True, fft={'on':False}, roll=False):
        """
        Validate the hyperparameters on the chosen set.
        Parameters
        ------
        hyperparams: list of tuples | tuple | 2D array
            The hyperparameters to validate.
            Each tuple must be in the form of (lsparse, lsmooth)
            2D array will be interpreted as a list of (lsparse, *lsmooth)
        dset: str
            which dataset to validate on. Must be either 'train' or 'val'
        avg: bool
            If True, return the average of the residuals.
            Otherwise, return the residuals for each train/val split
        fft: dict
            If fft['on'] is True, performs an FFT calculation and returns residuals corresponding to the FFT magnitude
            Otherwise, FFT is not calculated
            Requires an 'on' key (bool), and if 'on', an 'axis' (np.array) key corresponding to the independent variable axis
        Returns
        -------
        float | np.ndarray
            The L2 norm (no square) of the residuals.
            If avg is True, return the root-mean-squared of the L2 norm over the k splits
        """
        assert dset in ["train", "val"], "dset must be either 'train' or 'val'"
        if isinstance(hyperparams, list) or (isinstance(hyperparams, np.ndarray) and hyperparams.ndim == 2):
            return [self.calc_residual(h, dset, avg, fft=fft, roll=roll) for h in hyperparams]
        if isinstance(hyperparams, tuple):
            assert len(hyperparams) == 2, "Each hyperparam must be in the form of (lsparse, lsmooth)"
        elif isinstance(hyperparams, np.ndarray):
            assert hyperparams.ndim == 1 and hyperparams.size >= 2, "Each hyperparam must be in the form of (lsparse, lsmooth1, lsmooth2, ...)"
            hyperparams = (hyperparams[0], tuple(hyperparams[1:]))
        val_resid = np.zeros(self.k)
        if fft['on']:
            val_resid_fft = np.zeros(self.k)
        for s, spk in enumerate(self._spksolvers):
            X = spk.getXopt(*hyperparams, orig_scale=False).reshape((spk.Na, -1))
            if roll:
                X = np.roll(X,2)
            pctr = spk.precontracted[dset]
            val_resid[s] = calcL2fromContracted(X, pctr[0]/spk.AGscale**2, pctr[1]/spk.AGscale, pctr[2], spk._GtG)
            if fft['on']:
                freq_axis, fft_iter = fzp_fft_proc(fft['axis'], X.squeeze(), slice(None))
                amp = np.abs(fft_iter)**2
                val_resid_fft[s] = np.sum([np.sum(amp[ij]) for ij in harm_slice_generator(freq_axis)])
        if fft['on']:
            if avg:
                return np.mean(val_resid**2), np.mean(val_resid_fft)
            return val_resid, val_resid_fft
        else:
            if avg:
                return np.mean(val_resid**2)
            return val_resid

    @property
    def k(self):
        return len(self._spksolvers)

def parse_btb(btb):
    if np.ndim(btb) == 2: # in case the user forgot to take the trace
        return np.trace(btb)
    if np.ndim(btb) == 1 and btb.size == 1:
        return btb[0]
    if np.ndim(btb) == 0:
        return float(btb)
    raise ValueError("BtB must be a [2D array | 1D array with a single element | float]")

def parse_atb(atb):
    if atb.ndim == 1:
        return atb[:, None]
    return atb

def fzp_fft_proc(axis, spec, slicer):
    '''
    Calculate the fourier transform of the fzp over a slice

    Inputs
        spec (np.array): spectrum to transform
        slicer (slice): slice object corresponding to region to fft

    Returns
        freq_axis (np.array): frequency axis of transform
        fft (np.array): fourier transform
    '''
    n = 2**12 + spec.shape[0]
    fft = np.fft.fft(spec[slicer] - np.mean(spec[slicer]), n=n)
    half = n // 2
    dt = np.diff(axis)[0]
    freq_axis = np.fft.fftfreq(n, d=dt)
    pos_mask = freq_axis > 0
    freq_axis = freq_axis[pos_mask]
    fft = fft[pos_mask]
    fft[1:half] *= 2
    return freq_axis, fft

def harm_slice_generator(freq_axis, num=10, hor_thresh=20):
    '''
    Looks at the even number harmonics in the frequency axis and generates a list of slice objects for each

    Inputs
        freq_axis (np.array): positive valued frequency axis to look over
        num (int, optional): generate num slices (num*2 harmonic) (default is 5)
        hor_thresh (int, optional): threshold value to look on each side (default is 20)

    Returns
        slicers (list): list of slice objects corresponding to the harmonics
    '''
    slicers_first = []
    for i in range(num):
        slicers_first.append(slice(np.argmin(np.abs(freq_axis - (1/(2*(i+1))-1/(hor_thresh*2*(i+1))))), np.argmin(np.abs(freq_axis - (1/(2*(i+1))+1/(hor_thresh*2*(i+1)))))))
    slicers = []
    for i in slicers_first:
        if i.stop - i.start == 0:
            continue
        else:
            slicers.append(i)
    return slicers
