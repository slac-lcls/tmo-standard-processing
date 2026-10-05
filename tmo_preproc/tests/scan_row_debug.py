import pandas as pd
df = pd.read_csv('/tmp/scan_row_debug.csv')

print(df['step'].value_counts().sort_index())    # shots per step
print(df['row'].value_counts().sort_index())      # shots per accumulator row
print('unmapped (row == -1):', (df['row'] == -1).sum())

# distribution of motor values per row (are they consistent within a row?)
print(df.groupby('row')['motor_value'].agg(['count', 'mean', 'std', 'min', 'max']))
