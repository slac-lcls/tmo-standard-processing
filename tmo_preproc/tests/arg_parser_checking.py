import argparse

from tmo_preproc.configs.config_utils import gen_cnfg_name,common_config_arguments


parser = argparse.ArgumentParser(description="Preprocessing Tabulation Application")
parser = common_config_arguments(parser)

ARGS = parser.parse_args()

print(ARGS.RUN_NUM)

