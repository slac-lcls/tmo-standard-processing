def gen_cnfg_name(endstation,op_configuration_name):
    "need to have this function to handle the '_' when using non-default op-configuration file."

    out = f'configs.op_{endstation}_config'
    if len(op_configuration_name) > 0:
        out = out + f'_{op_configuration_name}'
    return out


