#!/bin/bash

./op_arp.sh -r 231 -e tmo101204825 -c streaking_msc
./op_arp.sh -r 74 -e tmo101628526 -l True -c static_spook -R True -n 2 -t 10
./preproc_tab.sh -r 27 -e tmo101633026 -c atm
