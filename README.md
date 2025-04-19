# SHETRAN Python Optimisation Readme

_Ben Smith_

_July 2024_

## User Notes
- The Optimisation_Tracker should start with Run as the first entry.
- Data paths can be left blank if data is in the same folder as the simulation files. (blank or ./ or will look for data in the simulation folder) . 
- Both data paths are indexed with the row/column names, so make sure these are correct.
- The no-entry values should be -9999, not 9999.
- Leave Calibration Element Number as 0 for outlet.
- Groundwater level should be depth below ground surface (m).
- The 'Soil Numbers to Optimise' column in the baseflow boundary is only needed in the 'Soil Numbers to Optimise' row. These should be set with spaces or punctuation that is not a comma (',').
- Objective Functions just need to be true or false. THe code looks for a 't' so it doesn't matter how it is spelt etc.
- Adding in groundwater calibration will also affect the baseflow (if used in Optimisation_P_arameters.csv), which can cause simulations to crash.

## Development Notes
The Pearson's correlation is done using normalised timeseries. These are normalised over the calibration period. If they are normalised using the whole simulation (including the spinup) then the normalisation does not work well due to the discrepancy with the range of values as the simulaiton initialises.

### Parallelisation
Simulations can be conducted in parallel (when using the right machine, e.g. the Blades). Simulations _33029 - PyCal - a - SW Calibration Slow_ and _33029 - PyCal - b - SW Calibration Fast_ tested this on one catchment. The improvement between runs was faster using the simulations where only one or two simulations were run at once; this is most likely because running 25 simulations in parallel does not a significant improvement in knowledge between the first and second batches, whereas there are 25 improvements in the single processor.

However, if we assume that both models begin to plateau around 0.8 NSE and 350 simulations (although single processing is sooner and both go higher), this takes 350 model lengths in single processor mode, but only 20 or so in parallel mode. So, parallel is more efficient but parallel is faster.

### Multiobjective Calibration
By using multiple objective functions the path to 'good' simulations is not as smooth and takes a few more simulations.

### Sensitivity
Simulations are naturally more sensitive to ertain parameters over others. You will see this in the correlations between the parameter and the objective function.

### Parameters
For mediums with no groundwater, it is probably not worth going below 0.0001m/s.


### Troubleshooting

#### Base Flow Boundary
This must have dates in the correct format:\
    _Bottom flow boundary: 2, m3s_\
    _1980	1	1	0	0	0.0_\
    _2080	12	30	0	0	0.0_

The baseflow boundary units are given in ???


