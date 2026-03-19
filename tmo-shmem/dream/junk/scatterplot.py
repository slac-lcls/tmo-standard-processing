import numpy as np
from psmon import publish
from psmon.plots import XYPlot
from collections import deque
import bisect


class scatterplot:
    def __init__(self, name, maxlen, xlabel="", ylabel="", formats=".", x_sorted=False):
        self.name = name
        self.x = deque(maxlen=maxlen)
        self.y = deque(maxlen=maxlen)
        self.xlabel = xlabel
        self.ylabel = ylabel
        self.formats = formats
        if x_sorted:
            self.append = self.append_sorted

    def append(self, x, y):
        if x is None or y is None:
            return
        self.x.append(x)
        self.y.append(y)

    def append_sorted(self, x, y):
        if x is None or y is None:
            return

        if len(self.x) == self.x.maxlen:
            self.x.popleft()
            self.y.popleft()
        i = bisect.bisect(self.x, x)
        self.x.insert(i, x)
        self.y.insert(i, y)

    def update_plot(self, nevt, send=True):
        plot = XYPlot(
            nevt,
            self.name,
            np.array(self.x).flatten(),
            np.array(self.y).flatten(),
            formats=self.formats,
            xlabel=self.xlabel,
            ylabel=self.ylabel,
        )
        if send:
            publish.send(self.name, plot)
        else:
            return plot
