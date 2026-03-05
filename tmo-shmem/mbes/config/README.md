# MBES Configuration Files

This directory contains YAML configuration files for the MBES online analysis system. The configuration is split into three files for clarity:

## Configuration Files

### 1. `user_config.yaml` - **Edit this for each run**
Contains settings users typically change between runs:
- Experiment name and run number
- Which analysis modules to enable/disable
- Event classification sequences (duck/goose)
- Correlation plots to generate
- Basic thresholds

**Edit this file when:**
- Starting a new run
- Changing which detectors to analyze
- Changing which parameters to correlate
- Adjusting event classification

### 2. `expert_config.yaml` - **Rarely needs changes**
Contains advanced analysis parameters:
- Physical constants (HSD digitizer rate, etc.)
- Histogram bin edges for all data products
- Hit-finding algorithm parameters
- ATM analyzer configuration
- Performance tuning parameters

**Edit this file when:**
- Histogram ranges need adjustment
- Hit-finding thresholds need tuning
- Detector hardware specifications change

### 3. `display_config.yaml` - **Optional customization**
Contains plot appearance settings:
- Plot marker styles (points, lines, etc.)
- Axis labels and units
- Event classification display names
- Layout preferences

**Edit this file when:**
- Customizing plot appearance
- Changing axis labels or units
- Adding custom plot titles

## Migration from `config_analysis.py`

If you have an existing `config_analysis.py`, you can migrate to the new YAML system:

### Old format (Python):
```python
experiment_name = 'tmo100850024'
run_number = 164
perform_ATM_q = True
atm_epos_edges = [0, 2048, 10]
```

### New format (YAML):
```yaml
# user_config.yaml
experiment:
  name: tmo100850024
  run_number: 164

analysis_flags:
  perform_atm: true

# expert_config.yaml
atm:
  edge_position_edges: [0, 2048, 10]
```

## Using the Configuration

### In Python code:
```python
from config.config_loader import load_config

# Load configuration
cnfg = load_config()

# Access settings (same as before!)
print(cnfg.experiment_name)  # 'tmo100850024'
print(cnfg.run_number)       # 164
print(cnfg.perform_ATM_q)    # True
print(cnfg.atm_epos_edges)   # [0, 2048, 10]
```

The config loader provides **backward compatibility** - existing code that used `config_analysis.py` will work without changes!

## Benefits of YAML Configuration

1. **Easier to read and edit** - No Python syntax required
2. **Better organized** - Grouped by purpose (user/expert/display)
3. **Version control friendly** - Easier to see what changed between runs
4. **Comments** - Extensive documentation in the files themselves
5. **Validation** - Can add schema validation for safety

## Quick Start

1. Edit `user_config.yaml` for your experiment:
   ```yaml
   experiment:
     run_number: 164  # Change this!
   ```

2. Run analysis (no code changes needed):
   ```bash
   mpirun -n 4 python online_analysis.py
   ```

3. Config is automatically loaded from `./config/` directory

## Advanced Usage

### Loading from custom location:
```python
cnfg = load_config(config_dir='/path/to/configs')
```

### Loading specific files:
```python
cnfg = load_config(
    user_config='my_run_config.yaml',
    expert_config='custom_expert.yaml'
)
```

### Accessing nested values:
```python
# Original nested structure is preserved
cnfg.get_nested('atm', 'gauss_sigma')  # 25
```

## Troubleshooting

**Q: I get "Config file not found" warning**
- Make sure you're running from the `mbes/` directory, or
- Specify `config_dir` explicitly when calling `load_config()`

**Q: My old config_analysis.py isn't being used**
- The new system takes priority if YAML files exist
- To use old config temporarily, rename the `config/` directory

**Q: How do I validate my YAML syntax?**
- Use `python config/config_loader.py` to test loading
- Most editors have YAML syntax checking built-in

## File Format Notes

- **Lists**: Use square brackets `[1, 2, 3]` or dashes:
  ```yaml
  duck_sequence:
    - [evr, 280]
    - [evr, 282]
  ```

- **Booleans**: Use `true`/`false` (lowercase, no quotes)

- **Comments**: Start with `#`

- **Strings**: Usually don't need quotes, but use them for special characters

- **Scientific notation**: `2.0e-6` works fine
