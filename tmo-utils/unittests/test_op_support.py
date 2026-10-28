"""Unit tests for op_support.OutProdStreamer (the binned/folded streamer).

Feeds a stream of random events through the streamer and checks every
register against a brute-force numpy accumulation, including bins, folds,
partial final chunks, and empty cells (which normalize to nan).

Run single-process from the repo root:
    PYTHONPATH=$PWD python tmo-utils/unittests/test_op_support.py
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from tmo_utils.op_support import OutProdStreamer

SIZES = {'A': 7, 'B': 5, 'I': 1}
REGNAMES = ['A', 'I', 'AtA', 'AtB', 'AtI', 'ABI']
CHUNK = 5


def make_streamer(nbins, nfolds, comm=None):
    opconfig = {
        'regnames': list(REGNAMES),
        'chunk_size': CHUNK,
        'bin_dims': [nbins],
    }
    if nfolds > 1:
        opconfig['folds'] = nfolds
        opconfig['bin_dims_f'] = [nbins, nfolds]
    s2dmap = {k: k for k in SIZES}
    v2pmap = {k: (lambda x: x) for k in SIZES}
    pad = {k: np.zeros(n) if n > 1 else 0.0 for k, n in SIZES.items()}
    return OutProdStreamer(opconfig, pad, s2dmap, v2pmap, smd=comm, tab=False)


def brute_force(events, bin_dims):
    """Accumulate the same registers with plain numpy, then normalize."""
    sums = {}
    for qn in REGNAMES:
        if len(qn) == 1:
            shape = (SIZES[qn],)
        elif len(qn) == 3 and 't' in qn:
            shape = (SIZES[qn[0]], SIZES[qn[2]])
        else:
            shape = (SIZES[qn[0]], SIZES[qn[1]], SIZES[qn[2]])
        sums[qn] = np.zeros(tuple(bin_dims) + shape)
    ntot = np.zeros(tuple(bin_dims))

    for evt, idx in events:
        cell = tuple(idx)
        vec = {k: np.atleast_1d(np.asarray(evt[k], dtype=float)) for k in SIZES}
        ntot[cell] += 1
        for qn in REGNAMES:
            if len(qn) == 1:
                sums[qn][cell] += vec[qn]
            elif len(qn) == 3 and 't' in qn:
                sums[qn][cell] += np.outer(vec[qn[0]], vec[qn[2]])
            else:
                sums[qn][cell] += np.einsum(
                    'i,j,k->ijk', vec[qn[0]], vec[qn[1]], vec[qn[2]])

    out = {}
    with np.errstate(invalid='ignore', divide='ignore'):
        for qn, s in sums.items():
            extra = s.ndim - ntot.ndim
            out[qn] = s / ntot[(...,) + (None,) * extra]
    out['Ntot'] = ntot
    return out


def run_case(nbins, nfolds, nevents, seed):
    rng = np.random.default_rng(seed)
    streamer = make_streamer(nbins, nfolds)

    events = []
    for i in range(nevents):
        evt = {k: (rng.standard_normal(n) if n > 1 else float(rng.standard_normal()))
               for k, n in SIZES.items()}
        idx = [int(rng.integers(nbins))]
        if nfolds > 1:
            idx.append(int(rng.integers(nfolds)))
        events.append((evt, idx))
        streamer.run(evt, np.array(idx))
        streamer.update_single_shot(np.array(idx[:1]), 1000 + i)

    out = streamer.conclude()
    bin_dims = [nbins] + ([nfolds] if nfolds > 1 else [])
    expected = brute_force(events, bin_dims)

    assert np.array_equal(out['Ntot'], expected['Ntot']), \
        f'Ntot mismatch (bins={nbins}, folds={nfolds})'
    for qn in REGNAMES:
        got = np.asarray(out[qn])
        assert got.shape == expected[qn].shape, \
            f'{qn} shape {got.shape} != {expected[qn].shape}'
        assert np.allclose(got, expected[qn], equal_nan=True, atol=1e-10), \
            f'{qn} values mismatch (bins={nbins}, folds={nfolds})'
    assert len(out['timestamps']) == nevents
    print(f'  ok: bins={nbins} folds={nfolds} events={nevents}')
    return streamer


def test_memory_layout(streamer, nbins, nfolds):
    """The per-chunk scratch and the pre-reduce total must not carry the
    bin/fold dimensions: only Q_loctot may be full-size during the run.
    A second full-size copy per rank is what OOM'd 25-fold x 5-bin jobs
    inside the default 4 GB/CPU Slurm allocation."""
    streamer2 = make_streamer(nbins, nfolds)
    cells = nbins * (nfolds if nfolds > 1 else 1)
    for q, qn in enumerate(REGNAMES):
        loctot = streamer2.Q_loctot[q]
        scratch = streamer2.Q[q]
        assert scratch.numel() * cells <= loctot.numel(), (
            f'chunk scratch for {qn} carries the bin dims: '
            f'{tuple(scratch.shape)} vs per-cell {tuple(loctot.shape)}')
    assert sum(t.numel() for t in streamer2.Q_tot) * 8 < 2**20, (
        'Q_tot is fully allocated at instantiation; it should only be '
        'materialized on the root at output() time')
    print(f'  ok: memory layout (bins={nbins} folds={nfolds})')


def run_mpi_case(nbins, nfolds, nevents_per_rank):
    """Each rank streams its own events; the root's reduced output must match
    a brute-force accumulation over every rank's events (validates the
    root-only Reduce receive buffer)."""
    from mpi4py import MPI
    comm = MPI.COMM_WORLD
    rank, nranks = comm.Get_rank(), comm.Get_size()

    streamer = make_streamer(nbins, nfolds, comm=comm)

    all_events = []
    for r in range(nranks):
        rng = np.random.default_rng(100 + r)
        for i in range(nevents_per_rank):
            evt = {k: (rng.standard_normal(n) if n > 1 else float(rng.standard_normal()))
                   for k, n in SIZES.items()}
            idx = [int(rng.integers(nbins))]
            if nfolds > 1:
                idx.append(int(rng.integers(nfolds)))
            all_events.append((evt, idx))
            if r == rank:
                streamer.run(evt, np.array(idx))
                streamer.update_single_shot(np.array(idx[:1]), 1000 + i)

    out = streamer.conclude()
    if rank == 0:
        bin_dims = [nbins] + ([nfolds] if nfolds > 1 else [])
        expected = brute_force(all_events, bin_dims)
        assert np.array_equal(out['Ntot'], expected['Ntot']), 'MPI Ntot mismatch'
        for qn in REGNAMES:
            assert np.allclose(np.asarray(out[qn]), expected[qn],
                               equal_nan=True, atol=1e-10), f'MPI {qn} mismatch'
        assert len(out['timestamps']) == nranks * nevents_per_rank
        print(f'  ok: MPI ranks={nranks} bins={nbins} folds={nfolds}')
    else:
        assert out == {}, 'non-root ranks should return an empty dict'


if __name__ == '__main__':
    try:
        from mpi4py import MPI
        mpi_size = MPI.COMM_WORLD.Get_size()
    except ImportError:
        mpi_size = 1

    if mpi_size > 1:
        run_mpi_case(nbins=3, nfolds=4, nevents_per_rank=57)
        if MPI.COMM_WORLD.Get_rank() == 0:
            print('MPI TESTS PASSED')
    else:
        print('correctness vs brute force:')
        s1 = run_case(nbins=3, nfolds=4, nevents=137, seed=1)
        s2 = run_case(nbins=3, nfolds=1, nevents=61, seed=2)
        run_case(nbins=1, nfolds=2, nevents=23, seed=3)   # cells with 0 events
        print('memory layout:')
        test_memory_layout(s1, 3, 4)
        test_memory_layout(s2, 3, 1)
        print('ALL TESTS PASSED')
