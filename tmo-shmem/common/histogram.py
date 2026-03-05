import numpy as np
from psmon import publish
from psmon.plots import Image, Hist

# publish.init()


class histogram1d:
    def __init__(self, name, bins, xlabel="", ylabel="counts"):
        self.name = name
        self.bins = bins
        self.min = bins[-1]
        self.max = bins[0]
        self.xlabel = xlabel
        self.ylabel = ylabel
        self.nbins = len(bins)
        self.counts = np.zeros(
            3, dtype=np.int64
        )  # contains underflow, counts in hist, overflow
        self.hist = np.zeros((self.nbins - 1,), dtype=np.int64)

    def fill(self, value):
        if value is None:
            return
        index = np.digitize(value, self.bins)
        if value < self.min:
            self.min = value
        if value > self.max:
            self.max = value
        if index < 0:
            self.counts[0] += 1
        elif index >= self.nbins - 1:
            self.counts[2] += 1
        else:
            self.counts[1] += 1
            self.hist[index] += 1

    def update_plot(self, i, send):
        hist_title = self.name + " min:%.2E, max:%.2E, uflow:%i, oflow:%i, n:%i" % (
            self.min,
            self.max,
            self.counts[0],
            self.counts[2],
            self.counts[1],
        )
        hist = Hist(
            i, hist_title, self.bins, self.hist, xlabel=self.xlabel, ylabel=self.ylabel
        )
        if send:
            publish.send(self.name, hist)
        else:
            return hist


class histogram2d:
    def __init__(self, name, binsx, binsy, xlabel="", ylabel="", maxnorm=False):
        self.name = name
        self.binsx = binsx
        self.binsy = binsy
        self.counts = np.zeros(
            (3, 3)
        )  # contains the counts in the histogram in the central cell and the over/underflow values in the corresponding positions
        #  counts array visualized:
        #    x underflow,  | x in bounds,  |  x overflow,
        #    x overrflow   | y overflow    |  y overflow
        #  ----------------+---------------+---------------
        #    x underflow,  | x in bounds,  |  x overflow,
        #    y in bounds   | y in bounds   |  y in bounds
        #  ----------------+---------------+---------------
        #    x underflow,  | x in bounds,  |  x overflow,
        #    y underflow,  | y underflow   |  y underflow

        self.min_x = binsx[-1]
        self.min_y = binsy[-1]
        self.max_x = binsx[0]
        self.max_y = binsy[0]
        self.nx, self.ny = len(binsx), len(binsy)
        self.hist = np.zeros((self.nx, self.ny), dtype=np.int)
        self.xrange = self.binsx[-1] - self.binsx[0]
        self.yrange = self.binsy[-1] - self.binsy[0]
        self.xlabel = xlabel
        self.ylabel = ylabel
        self.scale = (self.xrange / self.nx, -self.yrange / self.ny)
        self.aspect = -self.scale[0] / self.scale[1]
        self.pos = (self.binsx[0], -self.binsy[0])
        self.maxnorm = maxnorm

    def fill(self, x, y):
        if x is None or y is None:
            return
        if x > self.max_x:
            self.max_x = x
        if x < self.min_x:
            self.min_x = x
        if y > self.max_y:
            self.max_y = y
        if y < self.min_y:
            self.min_y = y

        ix = np.digitize(x, self.binsx)
        count_index_x = 1
        if ix >= self.nx:
            count_index_x = 2  # overflow means index in counts array is 2
        if ix < 0:
            count_index_x = 0  # underflow means index in counts array is 0

        iy = np.digitize(y, self.binsy)
        count_index_y = 1
        if iy >= self.ny:
            count_index_y = 0  # overflow in y means that index is 0
        if iy < 0:
            count_index_y = 2

        self.counts[count_index_y, count_index_x] += 1
        if not (count_index_x == 1 and count_index_y == 1):
            return
        self.hist[ix, iy] += 1

    def fill_multi(self, xvec, yvec):
        """note: this can probably be done much more efficient. calling the single value fill is probably not the fastest solution."""
        if xvec is None or yvec is None:
            return
        for x, y in zip(xvec, yvec):
            self.fill(x, y)

    def update_plot(self, nevt, send=True):
        plot_title = (
            self.name
            + " minmax: x:%.1E,%.1E y:%.1E,%.1E  | under/overflow: x:%i,%i y:%i,%i "
            % (
                self.min_x,
                self.max_x,
                self.min_y,
                self.max_y,
                np.sum(self.counts[:, 0]),
                np.sum(self.counts[:, 2]),
                np.sum(self.counts[2, :]),
                np.sum(self.counts[0, :]),
            )
        )

        if self.maxnorm and self.counts[1, 1] != 0:
            img = self.hist.T / np.max(self.hist.T)
        else:
            img = self.hist.T
        plot = Image(
            nevt,
            plot_title,
            img,
            aspect_ratio=self.aspect,
            pos=self.pos,
            scale=self.scale,
            xlabel=self.xlabel,
            ylabel=self.ylabel,
        )
        if not send:
            return plot
        else:
            publish.send(self.name, plot)
