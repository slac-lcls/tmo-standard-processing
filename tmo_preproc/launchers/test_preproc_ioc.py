#!/usr/bin/env python
"""
test_preproc_ioc.py

Soft IOC standing in for testing offline on SDF,
so the EventHandler reset+save triggers can be tested without the tmo notepad PV IOC.


Trigger from another terminal:
    caput TMO:VARS:INT:10 1                 # reset
    caput TMO:VARS:STRING:10 "tmo101584326" # save (exp name)
"""
import os
from pcaspy import Driver, SimpleServer

PREFIX = 'TMO:VARS:'

pvdb = {
    'INT:10':    {'type': 'int',    'value': 0},    # reset trigger
    'STRING:10': {'type': 'string', 'value': ''},   # save: experiment name
}


class PreprocDriver(Driver):
    def write(self, reason, value):
        print(f'[ioc] {PREFIX}{reason} <- {value!r}', flush=True)
        self.setParam(reason, value)
        self.updatePVs()
        return True


if __name__ == '__main__':
    os.environ.setdefault('EPICS_CAS_INTF_ADDR_LIST', 'localhost')
    os.environ.setdefault('EPICS_CAS_BEACON_ADDR_LIST', 'localhost')

    server = SimpleServer()
    server.createPV(PREFIX, pvdb)
    PreprocDriver()

    print(f'serving under {PREFIX}:', flush=True)
    for name in pvdb:
        print(f'    {PREFIX}{name} ({pvdb[name]["type"]})', flush=True)
    print('Ctrl-C to stop.', flush=True)

    try:
        while True:
            server.process(0.1)
    except KeyboardInterrupt:
        print('\n[ioc] shutting down', flush=True)
