#!/bin/bash

# Run both terminals on the same node.
# Usage:  source test_preproc_ioc.sh          -> set CA env only
#         source test_preproc_ioc.sh True     -> set CA env and run the soft IOC

export EPICS_CA_ADDR_LIST=localhost
export EPICS_CA_AUTO_ADDR_LIST=NO
export EPICS_CAS_INTF_ADDR_LIST=localhost


if [ "$1" = "True" ]; then
    python test_preproc_ioc.py
fi

