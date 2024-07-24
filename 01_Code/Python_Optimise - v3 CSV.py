"""
--- Python Optimise Groundwater ---
--- Ben Smith ---------------------
--- 24/07/2024 --------------------

--- Notes ---


"""

# --- Import Packages ---
from Python_Optimise_Functions import *
import pandas as pd
import re
# import optuna  # https://optuna.readthedocs.io/en/stable/installation.html
# import time
# import random

root = 'O:/02_Simulations/Fortran Comparison/'

# ---  Load in the csv file containing the optimisation parameter values ---
file_path = "O:/02_Simulations/Fortran Comparison/Python Optimise Parameters.csv"
tables, table_names, _ = read_multiple_tables_from_csv(file_path)

# # Print each table
# for i, table in enumerate(tables):
#     print(f"Table {i + 1}:")
#     print(table)
#     print()


# --- Now find the parameters we want from the label list ---
# Find the index of the desired table name
table_name = 'SOIL'
table_name = table_name.lower()
for x in range(len(table_names)):
    if table_name in table_names[x]:
        print(table_names[x])

# Maybe:
# 0. Load in a new library file:
Original_LibraryFile_Name = '1001_LibraryFile.xml'
copy_library_inputs(library_filepath=root + '1001_APM_original/' + Original_LibraryFile_Name,
                    new_folder=root + '1001_APM - PyCal')

# 0.1 Create an optimised library file:
new_library_file = os.path.join(root, '1001_APM - PyCal', Original_LibraryFile_Name.split(".")[0] + "_opt_1.xml")
shutil.copy2(root + '1001_APM_original/' + Original_LibraryFile_Name, new_library_file)

# Get the library file lines:
with open(new_library_file, 'r') as file:
    librarylines = file.readlines()

# 1. Check each group to see how many entries there are, and to get the numbers of each soil type:
table_name = 'SOIL'
table_name = table_name.lower()
for x in range(len(table_names)):
    if table_name in table_names[x]:
        soil_params = tables[x]

# Get a list of the soils that need changing:
soil_numbers = soil_params['Soil Number'].unique()
for sn in soil_numbers:
    libline = [l for l in librarylines if l.startswith(f'<SoilProperty>{sn},')][0]
    libline_values = re.sub(r'SoilProperty|[<>/\n]', '', libline).split(',')
    # new_libline = f'<SoilProperty>{sn},Top_Coarse(18%:clayAnd:65%sand),0.403,0.025,60.0,0.0383,1.3774</SoilProperty>\n'
    new_libline = '<SoilProperty>'
    for p in range(len(libline_values)):
        parameter = set_trial_parameters(
            soil_params.columns[p+2].replace(' ', '_'),
            soil_params[(soil_params['Soil Number'] == sn) & (soil_params['Upper or Lower Bound'] == 'lower')][soil_params.columns[p+2]].values[0],
            soil_params[(soil_params['Soil Number'] == sn) & (soil_params['Upper or Lower Bound'] == 'upper')][soil_params.columns[p+2]].values[0],
            libline_values[p])

        new_libline = ','.join([new_libline, parameter])
    # Add on the xml closer and remove unneeded decimals (so that the soil numbers match):
    new_libline = ','.join([new_libline, '</SoilProperty>\n']).replace('.0,', ',')

