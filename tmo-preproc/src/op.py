import h5py
import numpy as np

def op2cov(op_atb, a,b):
    """
    Convert an outer-product to covariance
    """
    if np.ndim(a) == 1:
        return op_atb - a[:,None] * b[None, :]
    grid_shape = a.shape[:-1]
    assert grid_shape==op_atb.shape[:-2], f"{grid_shape} != {op_atb.shape[:-2]}"
    assert grid_shape==b.shape[:-1]
    cab = op_atb - a[..., :, None] * b[..., None, :]
    return cab


def cumsum_pmin(h5handle):
    """
    Cumulatively sum over the ToF dim of spectra B and D
    This converts a histogram to a series of integral with lower-bound fixed and upper-bound scanning.
    The lower-bound of ToF corrsponds to upper-bound of p, so effectively this is scanning pmin
    e.g. B -> cumsum(B, axis=B.dimToF)
    e.g. AtB -> cumsum(AtB, axis=B.dimToF)
    """
    out = {}
    fh = h5handle
    # print("Ntot = ",fh["Ntot"][...])
    # Npm = {}
    # Npm["B"] = fh["MRCOcfg/Tbin0"].shape[-1]-1 # these are extended bins
    # Npm["D"] = fh["MRCOcfg/Tbin1"].shape[-1]-1 # these are extended bins
    for s in ["B", "D"]:
        out[s] = np.cumsum(fh[s][...], axis=-1)
        out[f"At{s}"] = np.cumsum(fh[f"At{s}"][...], axis=-1)
        out[f"Gt{s}"] = np.cumsum(fh[f"Gt{s}"][...], axis=-1)
    for s1, s2 in [("B","B"), ("B","D"), ("D","D")]:
        key = f"{s1}t{s2}"
        tmp = np.cumsum(fh[key][...], axis=-3) # this is s1.dimToF
        out[key] = np.cumsum(tmp, axis=-1) # along s2.dimToF
    return out


def converto_covs(oph5path, pmin_select):
    cov = {}
    pcov = {}
    if isinstance(pmin_select, int):
        pmin_select = {"B":pmin_select, "D":pmin_select}
    with h5py.File(oph5path) as fh:
        tofsummed = cumsum_pmin(fh)
        print("Ntot = ",fh["Ntot"][...])
        Tbin0 = fh["MRCOcfg/Tbin0"][...]
        Tbin1 = fh["MRCOcfg/Tbin1"][...]
        HSD_DT = fh["MRCOcfg"].attrs["DT"]
        print("BToF in", Tbin0[:,[0,pmin_select["B"]+1]]/HSD_DT, ". DToF in", Tbin1[:,[0,pmin_select["D"]+1]]/HSD_DT )
        avg = {"G": fh["G"][...]}
        for s in ["B", "D"]:
            pm = pmin_select[s]
            avg[s] = tofsummed[s][...,pm]
            op = tofsummed[f"Gt{s}"][..., pm]
            cov[f"G{s}"] = op2cov(op, avg["G"], avg[s])
        for s1, s2 in [("B","B"), ("B","D"), ("D","D")]:
            pm1, pm2 = pmin_select[s1], pmin_select[s2]
            op = tofsummed[f"{s1}t{s2}"][...,pm1,:,pm2]
            cov[s1+s2] = op2cov(op, avg[s1], avg[s2])
        cGG = op2cov(fh["GtG"][...], avg["G"], avg["G"])
    for s1, s2 in [("B","B"), ("B","D"), ("D","D")]:
        linreg = np.linalg.solve(cGG, cov[f"G{s2}"]) # (Nbin, 1, s2.Nchn)
        d = cov[f"G{s1}"].transpose((0,2,1)) @ linreg
        # print(np.linalg.norm(d), np.linalg.norm(cov[s1+s2]))
        pcov[s1+s2] = cov[s1+s2] - cov[f"G{s1}"].transpose((0,2,1)) @ linreg
    cov["GG"] = cGG
    return avg, cov, pcov


def oph5_overview(fpath, indent=''):
    if isinstance(fpath, h5py.Group):
        print("/")
        print(indent+".Attrs=", dict(fpath.attrs))
        for ky in fpath:
            print(indent+"/"+ky, end=' ')
            oph5_overview(fpath[ky], indent+'  ')
        return
    elif isinstance(fpath, h5py.Dataset):
        # print(f"=Dataset({fpath.shape})")
        print(f"=Dataset({fpath.shape}, dtype={fpath.dtype})")
        return
    with h5py.File(fpath) as fh:
        oph5_overview(fh)