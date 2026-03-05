from socket import gethostname
from pathlib import Path


def locate_import_path():
    p = Path("/cds/home/opr/tmoopr/tmo_ana")
    if gethostname()[:3] != "sdf":  # Running on shmem
        return str(p)
    ## Turns out running on S3DF, then slash into wherever there is a copy of tmo_utils
    try:
        p = Path.home()
        p = p / "dev"  # CHANGE THIS LINE
        assert (p / "tmo_utils").is_dir(), f"tmo_utils not found under {str(p)}"
    except:
        p=Path("/sdf/home/k/kborne/dev")
    return str(p)
