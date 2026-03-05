import numpy as np
from matplotlib import pyplot as plt

import h5py

with h5py.File("L10437r352.h5") as fh:
    raw = fh["avgFZP/raw"][...]
    proc = fh["avgFZP/proc"][...]
print("spectrum length =", raw.size)

def plotres(raw, proc):
    fig = plt.figure(figsize=(6,4))
    slcs = [slice(300, 360), slice(None), slice(990, 1058), slice(1500,1560)]
    axs = [plt.subplot(2,3,4), plt.subplot(2,1,1), 
           plt.subplot(2,3,5), plt.subplot(2,3,6)]
    for ax, slc in zip(axs, slcs):
        plt.sca(ax)
        plt.plot(np.arange(raw.size)[slc], raw[slc], label="Raw")
        plt.plot(np.arange(raw.size)[slc], proc[slc], label="Processed")
    axs[1].set_ylabel("Mean FZP [arb.]")
    axs[0].set_xlabel("hv [FZPpx]")
    axs[-1].set_xlabel("hv [FZPpx]")
    axs[-2].axvline(1023.5, c='k',lw=1)
    axs[0].legend()
    plt.tight_layout()

plotres(raw,proc)
plt.savefig("fzpproc_testres.jpg", dpi=200)