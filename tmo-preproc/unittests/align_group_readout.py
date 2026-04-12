import h5py


file = 'mysmallh5.h5'

with h5py.File(file) as h5:

    fast_timestamps = h5['timestamp'][...]
    slow_timestamps = h5['slow']['timestamp'][...]

    # for key in h5['slow']:
    #     print(key)

print('fast timestamps', fast_timestamps)
print('slow timestamps', slow_timestamps)