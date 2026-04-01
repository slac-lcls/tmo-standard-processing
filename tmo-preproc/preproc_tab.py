import argparse, importlib, os, sys, time

import psana

import numpy as np

from collections import OrderedDict
from functools import partial
from mpi4py import MPI


from configs.config_utils import gen_cnfg_name

sys.path.append(
    os.path.join(
        os.path.dirname(__file__),
          "..")
          )

from tmo_utils.tmo_analyzers import ATMAnalyzer, EventProcessor
from tmo_utils.atm_utils import accumulate_init_bg
from tmo_utils.tmo_ana_tools import FEXpad_peaks2hits
from tmo_utils.utils import DAQ_detector_checking

gen_cnfg = importlib.import_module("configs.general_config")

os.environ["PS_SRV_NODES"] = str(gen_cnfg.PS_SRV_NODES)
os.environ["PS_EB_NODES"] = str(gen_cnfg.PS_EB_NODES)

comm = MPI.COMM_WORLD
rank = comm.Get_rank()
size = comm.Get_size()

mode = os.environ.get("PS_PARALLEL", "mpi")
if rank == 0:
    print("mode: ", mode)

if rank == 0:
    print("Size: {0}".format(size))
    print("{0} loading data".format(rank))
else:
    print("{0} loading data".format(rank))

parser = argparse.ArgumentParser(description="Preprocessing Tabulation Application")
parser.add_argument("-r", "--run", type=int, required=True, help="Run number")
parser.add_argument(
    "-w",
    "--save_waveform",
    action="store_true",
    help="Flag to save full waveforms.",
    default=False,
)
parser.add_argument(
    "-c",
    "--config",
    type=str,
    help="Suffix for the config file to be read e.g., preproc_tab_config_suffix.py",
    default="",
)
parser.add_argument(
    "-e",
    "--experiment",
    type=str,
    help=f"Experiment for local variables (usually with the ARP, will bypass any experiment name in the config files = {gen_cnfg.EXPNAME}",
    default="",
)
parser.add_argument(
    "-l",
    "--live_mode",
    type=bool,
    help="Run in live mode reading from the ffb servers",
    default=False,
)
ARGS = parser.parse_args()

if len(ARGS.experiment) > 0:
    EXPNAME = ARGS.experiment
    print(f"Getting {EXPNAME} from command line argument, bypassing the config file")
else:
    EXPNAME = gen_cnfg.EXPNAME
    print(f"Getting {EXPNAME} from the config file")

if gen_cnfg.endstation == "dream":
    ip = "ip2"
else:
    ip = "ip1"

cnfg_path = gen_cnfg_name("preproc_tab", "mrco", ARGS.config)

cnfg = importlib.import_module(cnfg_path)
if rank == 0:
    print(f"Writing general config file:\n----------")
    with open(gen_cnfg.__file__, "r") as f:
        gen_cnfg_txt = f.read()
        print(gen_cnfg_txt)
    print(f"----------\nFinish writing general config file\n")
    print(f"Reading from preproc_tab config file: {cnfg_path}\n")
    print(f"Writing contents of config file:\n----------")
    with open(cnfg.__file__, "r") as f:
        cnfg_txt = f.read()
        print(cnfg_txt)
    print(f"----------\nFinish writing config file\n")
else:
    with open(gen_cnfg.__file__, "r") as f:
        gen_cnfg_txt = f.read()
    with open(cnfg.__file__, "r") as f:
        cnfg_txt = f.read()

version = cnfg.data_version  # changeme
preprocessed_folder = "/sdf/data/lcls/ds/tmo/{}/scratch/preproc/{}/".format(
    EXPNAME, version
)
hsd_roi = cnfg.hsd_roi

if os.path.isdir(preprocessed_folder):
    if rank == 0:
        print("preprocessed_folder exists: ", preprocessed_folder)

else:
    if rank == 0:
        print("preprocessed_folder does not exist, creating: ", preprocessed_folder)

    os.makedirs(preprocessed_folder)


filename = preprocessed_folder + "run{}_{}.h5".format(ARGS.run, version)


if int(EXPNAME[-2:]) >= 25:
    fzp_name = "fzp_piranha"
    atm_piranha_name = "atm_piranha_ip1"
    atm_opal_name = "atm_opal_ip1"
else:
    fzp_name = "tmo_fzppiranha"
    atm_piranha_name = "tmo_atmpiranha"
    atm_opal_name = "tmo_atmopal"

if int(EXPNAME[-2:]) >= 26:
    gmd_readout = "energy"
    tmo_dest = [("evr", 136)]
    tmo_dest_init_bkg = -1
else:
    gmd_readout = "milliJoulesPerPulse"
    tmo_dest = [("dest", 4)]
    tmo_dest_init_bkg = 4

# ds instantiation migrated to right before the event loop, to accommodate ATM bg initialization


print("making atm analyzer: rank", rank)
atm_analyzer = ATMAnalyzer(**gen_cnfg.ATMcnfg)


if gen_cnfg.perform_ATM_q:
    print("initializing background: rank", rank)
    accumulate_init_bg(
        atm_analyzer,
        100,
        EXPNAME,
        ARGS.run,
        comm,
        ps,
        tmo_dest_init_bkg,
        verbose=False,
        live_mode=gen_cnfg.live_mode,
    )
    atm_analyzer.roi = atm_analyzer.identify_roi()
    print("background initialized: rank", rank)
Nfound = 0
Nbad = 0
times = None


HSD_BIN = 10**-6 / 59_400
hsd_preal_dict = {
    key: {"times": np.arange(0, 59_400) * HSD_BIN, 0: np.zeros(59_400)}
    for key in cnfg.hsd_slct
}
wav8_preal_dict = {key: np.arange((256)) for key in cnfg.wav8_hsd_slct}


det_rollcall = OrderedDict(
    {
        (gen_cnfg.endstation + "_hsd", "raw", "padded"): {
            "name": "hsd_padded",
            "break": True,
            "preal": hsd_preal_dict,
        },
        ("timing", "raw", "eventcodes"): {
            "name": "evr",
            "break": True,
            "preal": [1] * 288,
        },
        ("xgmd", "raw", gmd_readout): {
            "name": "xgmd_energy",
            "break": False,
            "preal": 10**-6,
        },
        ("xgmd", "raw", "RMS_E1"): {
            "name": "xgmd_e1",
            "break": False,
            "preal": 10**-6,
        },
        ("xgmd", "raw", "RMS_E2"): {
            "name": "xgmd_e2",
            "break": False,
            "preal": 10**-6,
        },
        ("gmd", "raw", gmd_readout): {
            "name": "gmd_energy",
            "break": False,
            "preal": 10**-6,
        },
        ("gmd", "raw", "RMS_E1"): {
            "name": "gmd_e",
            "break": False,
            "preal": 10**-6,
        },
        ("timing", "raw", "destination"): {"name": "dest", "break": True, "preal": -1},
        (atm_piranha_name, "raw", "raw"): {
            "name": "imtt",
            "break": False,
            "preal": np.zeros((2048)),
        },
        (fzp_name, "raw", "raw"): {
            "name": "fzp",
            "break": False,
            "preal": np.zeros((2048)),
        },
        (f"laser_wav8_{ip}", "raw", "raw_all"): {
            "name": "wav8",
            "break": False,
            "preal": wav8_preal_dict,
        },
    }
)


print("making data source: rank", rank)

ds = psana.DataSource(
    exp=EXPNAME, run=ARGS.run, live=ARGS.live_mode, xdetectors=["epics"]
)
print("making small data: rank", rank)
smd = ds.smalldata(filename=filename, batch_size=cnfg.batch_size)


# values to not send to callback
rm_keys = [
    "hsd_padded",
    "evr",
    "imtt",
    "atm_bkg",
    "atm_is_bg",
    "atm_r_contra_filt",
    "atm_bkg",
    "atm_r_contra_mean",
    "var_hsd_hf_times",
    "var_hsd_hf_heights",
    "hsd_fex_max",
    "duck_q",
    "goose_q",
    "wav8",
]

# values to not send to callback depending on config flags
if not cnfg.record_fzp:
    rm_keys.append("fzp")
if not cnfg.record_atmRc:
    rm_keys.append("atm_r_contra")
if (not cnfg.record_wav8_waveforms) and (cnfg.record_wav8):
    [rm_keys.append("wav8_wf_" + str(key)) for key in cnfg.wav8_hsd_slct]
if not cnfg.record_hsd_waveforms:
    [rm_keys.append("hsd_padded_" + str(key)) for key in cnfg.hsd_slct]
if not gen_cnfg.record_hsd_hf_diagnostics:
    [rm_keys.append("var_hsd_hf_heights_" + str(key)) for key in cnfg.hsd_slct]
    [rm_keys.append("var_hsd_hf_heights_" + str(key) + "_len") for key in cnfg.hsd_slct]
    [rm_keys.append("hsd_fex_max_" + str(key)) for key in cnfg.hsd_slct]

for run in ds.runs():
    try:
        if gen_cnfg.endstation == "mrco":
            flip_polarity = False
        elif gen_cnfg.endstation == "mbes":
            flip_polarity = True
        else:
            print("bad endstation selected, exiting")
            sys.exit()

        if (gen_cnfg.endstation + "_hsd", "raw", "padded") in det_rollcall.keys():
            print("Doing hit-finding on the padded FEX")
            baseline = float(
                run.Detector(gen_cnfg.endstation + "_hsd")
                .raw._seg_configs()[0]
                .config.user.fex.corr.baseline
            )
            hsd_hf_analyzers = partial(
                FEXpad_peaks2hits,
                find_peaks_kwargs=gen_cnfg.hf_cnfg,
                baseline=baseline,
                flip_polarity=flip_polarity,
                fex_scale=16,
            )
        elif (gen_cnfg.endstation + "_hsd", "raw", "waveforms") in det_rollcall.keys():
            print("Doing hit-finding on the Raw")
            baseline = 2048.0
            hsd_hf_analyzers = partial(
                FEXpad_peaks2hits,
                find_peaks_kwargs=gen_cnfg.hf_cnfg,
                baseline=baseline,
                flip_polarity=flip_polarity,
                fex_scale=1,
            )
        else:
            print("bad hsd-detector selected for hit finding")
            sys.exit()

        if not cnfg.perform_tptc_calc:
            del (
                det_rollcall[("xgmd", "raw", "RMS_E1")],
                det_rollcall[("xgmd", "raw", "RMS_E2")],
                det_rollcall[("gmd", "raw", "RMS_E1")],
            )

        evt_processor = EventProcessor(
            atm_analyzer,
            hsd_hf_analyzers,
            hsd_slct=cnfg.hsd_slct,
            tmo_dest=tmo_dest,
            perform_ATM_q=gen_cnfg.perform_ATM_q,
            perform_hf_q=True,
            process_wav8=cnfg.record_wav8,
            wav8_hsd_slct=cnfg.wav8_hsd_slct,
            duck_seq=gen_cnfg.duck_seq,
            goose_seq=gen_cnfg.goose_seq,
            perform_fzp_cc_q=cnfg.perform_fzp_cc_q,
            perform_tptc_conversion=cnfg.perform_tptc_calc,
            tptc_cnfg=gen_cnfg.tptc_cnfg,
        )

    except Exception as e:
        print(e)
        print("evt_processor not seen on rank", rank)

    print(f"stepping into experiment on rank {rank}/{size}")

    # adding the scan values to the dictionary
    if size == 1 or (size - (gen_cnfg.PS_SRV_NODES)) > rank:
        scaninfo = list(run.scaninfo.items())
        for i in range(2, len(scaninfo)):
            # motor = list(run.scaninfo.items())[i][0][0]
            det_rollcall.update(
                {
                    scaninfo[i][0][0]: {
                        "name": "scan_var_{0}".format(i - 2),
                        "break": True,
                        "preal": np.nan,
                    }
                }
            )

    else:
        print(f"Rank {rank} will not see scan variables")

    det_rollcall = DAQ_detector_checking(
        det_rollcall, run, live_mode=False
    )  # function that builds the detector attributes to read in the data

    #     if hasattr(run, 'epicsinfo'):
    #         epics_strs = [item[0] for item in run.epicsinfo.keys()][1:] # first one is weird
    #         epics_detectors = [run.Detector(item) for item in epics_strs]

    build_tic, build_time, build_evts = time.time(), 0, 0

    readin_tic, readin_time, readin_evts = time.time(), 0, 0

    process_tic, process_time, process_evts = time.time(), 0, 0

    callback_tic, callback_time, callback_evts = time.time(), 0, 0

    initialize_timing = True
    for nevt, evt in enumerate(run.events()):
        if initialize_timing:
            t0_timestamp = evt.timestamp
            initialize_timing = False
        if nevt % 1000 == 0:
            print(
                f" time since start : {int((evt.timestamp - t0_timestamp) * 10**-9)} seconds : {nevt} : on rank {rank} ~ "
            )

        build_time += time.time() - build_tic
        build_evts += 1
        if build_evts % 1000 == 0:
            print(
                f"build time = {int((10**6 * (build_time / build_evts)))} us on rank {rank} ~ "
            )

        readin_tic = time.time()

        data = {}

        skip_q = False

        tic = time.time()
        for det_atts in det_rollcall.values():
            value = det_atts["atts"](evt)

            if (value is None) and (
                det_atts["break"]
            ):  # shot will be skipped ~ important data returned None
                if gen_cnfg.det_fail_readback:
                    print(
                        "critical failed detector {0} on shot {1} : detector failed number {2}".format(
                            det_atts["name"], nevt, det_atts["failed"]
                        )
                    )
                det_atts["failed"] += 1
                skip_q = True
                break
            elif (value is None) and (
                not det_atts["break"]
            ):  # data will be preallocated ~ unimportant detector returned None
                data[det_atts["name"]] = det_atts["preal"]
                if gen_cnfg.det_fail_readback:
                    print(
                        "unimportant failed detector {0} on shot {1}, detector failed number {2}".format(
                            det_atts["name"], nevt, det_atts["failed"]
                        )
                    )
                det_atts["failed"] += 1

            else:
                data[det_atts["name"]] = value

        if skip_q:
            build_tic = time.time()
            Nbad += 1
            build_tic = time.time()

            continue  # skip this shot

        readin_time += time.time() - readin_tic
        readin_evts += 1
        if readin_evts % 1000 == 0:
            print(
                f"read in time = {int((10**6 * (readin_time / readin_evts)))} us on rank {rank} ~ "
            )

        process_tic = time.time()
        data = evt_processor.process_smd_dict(data)
        [
            data.update({"evr_" + str(val): data["evr"][val]})
            for val in gen_cnfg.evrs_slct
        ]

        process_time += time.time() - process_tic
        process_evts += 1
        if process_evts % 1000 == 0:
            print(
                f"process time = {int((10**6 * (process_time / process_evts)))} us on rank {rank} ~ "
            )

        # Get rid of the dictionaries in data dictionary so small-data tools can handle it ...

        for key in rm_keys:
            if key in data.keys():
                del data[key]

        for key in cnfg.hsd_slct:
            arr_in_roi = np.array(
                [
                    1 if ((time_iter >= hsd_roi[0]) and (time_iter < hsd_roi[1])) else 0
                    for time_iter in data[f"var_hsd_hf_times_{key}"]
                ]
            )
            data[f"hsd_roi_{key}"] = np.sum(arr_in_roi)

        callback_tic = time.time()
        smd.event(evt, **data)
        callback_time += time.time() - callback_tic
        callback_evts += 1
        if callback_evts % 1000 == 0:
            print(
                f"callback time = {int((10**6 * (callback_time / callback_evts)))} us on rank {rank} ~ "
            )

        Nfound += 1

        build_tic = time.time()


if smd.summary:
    print(f"Rank : {rank} writing the summary")

    Nbad = smd.sum(Nbad)
    Nfound = smd.sum(Nfound)
    summary_info = {}  # a nested dictionary that will be flattened within smd.save_summary

    detector_list = []
    for key in det_rollcall.keys():
        detector_list.append(
            str(key)
            .replace("'", "")
            .replace("(", "")
            .replace(")", "")
            .replace(", ", "-")
        )
    summary_info["det_rollcall"] = detector_list
    for i in range(2, len(scaninfo)):
        summary_info["scan_var_name_" + str(i - 2)] = str(scaninfo[i][0][0])
    summary_info["ATMdesc"] = atm_analyzer.export_state

    with open(gen_cnfg.__file__, "r") as f:
        gen_cnfg_txt = f.read()
        summary_info["gen_cnfg"] = np.array(gen_cnfg_txt.encode("utf-8"), dtype="S")
    with open(cnfg.__file__, "r") as f:
        cnfg_txt = f.read()
        summary_info["cnfg"] = np.array(cnfg_txt.encode("utf-8"), dtype="S")
    smd.save_summary(
        summary_info,
        Nfound=Nfound,
        Nbad=Nbad,
    )


smd.done()
