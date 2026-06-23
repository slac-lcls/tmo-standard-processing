
_verbose_level = 0

def set_verbose(level):
    """Set global verbosity level (0=off, 1=info, 2=debug, 3=trace)"""
    global _verbose_level
    _verbose_level = level

def vprint(level, *args, **kwargs):
    """Print if verbosity >= level"""
    if _verbose_level >= level:
        print(*args, **kwargs, flush=True)