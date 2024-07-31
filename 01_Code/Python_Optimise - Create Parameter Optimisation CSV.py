# This will build a csv that you can edit and use in the optimisation.
# Delete the SoilProperty/VegetationDetail rows that you are not interested in changing.
# Function only requires path to library file, which should be in the folder that is going to be optimised.

from Python_Optimise_Functions import *

root = 'S:/02 - Python Optimiser/02_Simulations/'
p = root + 'Fortran Comparison/33029_AMP - PyCal - SW Calibration/33029_LibraryFile.xml'
library_file_text = read_library_file(p)
