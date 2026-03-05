#MPI setup
from mpi4py import MPI
comm = MPI.COMM_WORLD
rank = comm.Get_rank()
size = comm.Get_size()

from collections import OrderedDict
from event_handler import EventHandler
from event_processor import EventProcessor

#Dictionary of detectors and data sources to load 
det_call_dict = OrderedDict({
    ('timing', 'raw', 'eventcodes')     : {'name': 'evr'          ,  'break': False,   'preal':  [1]*288},
    ('xgmd',   'raw', 'energy')         : {'name': 'gmd_energy'   ,  'break': False,   'preal':  1},
    ('gmd',    'raw', 'energy')         : {'name': 'xgmd_energy'  ,  'break': False,   'preal':  1},
    ('timing', 'raw', 'destination')    : {'name': 'dest',           'break': False,   'preal':  4}, 
    ('tmo_atmpiranha',  'raw', 'raw')   : {'name': 'imtt',           'break': False,   'preal':  np.zeros((2048))},
    ('tmo_atmopal',     'raw', 'image') : {'name': 'imtt_opal',      'break': False,   'preal':  np.zeros((1024,1024))},
    ('tmo_fzppiranha',  'raw', 'raw')   : {'name': 'im_fzp',         'break': False,   'preal':  np.zeros((2048))}
})



def create_dummy_function(preallocated_value):
    """
    In the event that the detector that we want to call is not in the DAQ ~ but we want to proceed with the analysis, we will simply create a dummy
    function that can act as the exp.Detector('key') attributes.
    Whenever this attribute is called with the event generator ~ it will simply spit out the preallocated thing we wanted.
    """
    def dummy_function(*args, **kwargs):
        return preallocated_value
    return dummy_function

def DAQ_detector_checking(det_call_dict,exp_run):
    daq_dict = exp_run.detinfo # call a list of detectors and attributes from the DAQ

    for value in daq_dict.items():
        print(value)

    # build list of tuples for the detectors in DAQ and the detectors you want to call for easy comparison ...
    
    # DAQ list ~ put the attribute into the key tuple
    det_call_tuple = [key+tuple([att]) for key,value in daq_dict.items() for att in value] 
    
    # Call list ~ just get the keys that are tuples themselves in form ('detector', 'data format', 'parameter attribute')
    daq_tuple = det_call_dict.keys()
    
    common = set(daq_tuple).intersection(set(det_call_tuple)) # returns keys that are in both list
    missing = set(daq_tuple).difference(set(det_call_tuple))  # returns keys that in call dictionary but are missing in the DAQ list

    print('\n In DAQ:')
    for element in common:
        print(f"\t {element}")
        det_call_dict[element]['atts'] =  getattr(getattr(
                exp_run.Detector(element[0]),  # 'detector'
                element[1]),                   # 'data format'
                element[2])                    # 'parameter attribute'
        det_call_dict[element]['failed'] = 0
            
    print('\n Not in  DAQ: ')
    for element in missing:
        print(f"\t {element}")

        if  det_call_dict[element]['break'] is False:
            print('\t \t We decided we dont want this detector ~ we will preallocate every shot')
            det_call_dict[element]['atts'] = create_dummy_function(det_call_dict[element]['preal'])
        elif det_call_dict[element]['break'] is True:
            print('\t \t We decided we want this detector ~ so we are breaking')
            sys.exit()
        else:
            print(f'Something is wrong with prealocation flag in {element}')
    return det_call_dict

def read_data(det_call_dict):
	"""This functions read all the data from the detectors in det_call_dict. We return None if a critical det is broken. """
    for det_atts in det_call_dict.values():
        value = det_atts['atts'](evt) 
        if   (value is None)  and (det_atts['break']):    # shot will be skipped ~ important data returned None
            print('critical failed detector {0} on shot {1} : detector failed number {2}'.format(det_atts['name'],nevt,det_atts['failed']))
            det_atts['failed'] +=1
            return None
        elif (value is None) and (not det_atts['break']):    # data will be preallocated ~ unimportant detector returned None
            data_dict[det_atts['name']] = det_atts['preal']
            print('unimportat failed detector {0} on shot {1}, detector failed number {2}'.format(det_atts['name'],nevt,det_atts['failed']))
        else:
            data_dict[det_atts['name']] = value
    return data_dict
            
def callback_wrapper(data_dict):
    """
    attribute callback in the event_handler class that will do all the additional multi-shot processing and plotting
    """
    evt_handler.callback(data_dict)
    
if __name__=="__main__":

    tic = time.time()
    """
    to get the shared memory version running, ssh to psdev and then ssh to drp-neh-cmp007 
    to read from xtc, ssh to psana
    make sure that conda2 python environment is set: source /cds/sw/ds/ana/conda2/manage/bin/psconda.sh 
    to check the rate of the DAQ, go to (check out MEB event rate):
    https://pswww.slac.stanford.edu/system/grafana/d/FyA_DdXmz/teb-performance?orgId=1&var-instrument=tmo&var-partition=0&from=now-5m&to=now&refresh=5s
    """

    print("\n Host Name: {0} \n".format(gethostname()))
    callback_rank = size-1 if gethostname()[:5]=='psana' else 0

    if rank == callback_rank: # initialize object used in the callback function here.
        global evt_handler
        evt_handler = EventHandler()

    os.environ['PS_SRV_NODES']='1'

    host_prefix = gethostname()[:3] 
    if host_prefix =='sdf':
        exp_name = 'tmox1016823'; run_num = 17  #MRCO commissioning
        # exp_name = 'tmoc00123';    run_num = 22  #TMO Run 23 commissioning
        ds = ps.DataSource(exp= exp_name,run=[run_num])
    elif host_prefix =='drp':
        ds = ps.DataSource(shmem='tmo_meb1')
    else:
        print("\n Improper host name for shared memory: {0}, \n exiting \n".format(gethostname()))
        sys.exit()

    smd = ds.smalldata(batch_size=1, callbacks=[callback_wrapper])
    
    for exp_run in ds.runs():

        det_call_dict = DAQ_detector_checking(det_call_dict,exp_run) 

        # Looping over all events
        for nevt,evt in enumerate(exp_run.events()):
            try:
                data_dict = read_data(det_call_dict)   
                if data_dict is None:
                    continue
                smd_dict = event_processor.process_event(data_dict) 
                smd.event(evt,**smd_dict)   

            except Exception as e: # catch all exceptions and try and troubleshoot
                exc_type, exc_obj, exc_tb = sys.exc_info()
                fname = os.path.split(exc_tb.tb_frame.f_code.co_filename)[1]
                # print(f'Error Occured on shot: {nevt} rank :{rank}')
                # print(f'\t {exc_type}, {fname}, {exc_tb.tb_lineno} \n')
                print(e);
                
        smd.done()

    toc = time.time()
    print(f'time with {len(hsd_slct)} detectors and {nevt} events: {toc-tic}')
