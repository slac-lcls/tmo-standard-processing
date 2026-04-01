def gen_cnfg_name(processing_method,endstation,configuration_name):
    "need to have this function to handle the '_' when using non-default op-configuration file."

    out = f'configs.{processing_method}_{endstation}_config'
    if len(configuration_name) > 0:
        out = out + f'_{configuration_name}'
    return out


