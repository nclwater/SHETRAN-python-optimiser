"""
This script will allow you to visualise the Optimisation_Report.csv interactively.
Run the script and paste the default IPN into your browser: http://127.0.0.1:8050/
Change the path to the csv file below.

Todo - add a function for plotting the timeseries interactively and selecting the timeseries number from a dropdown.
"""
import os
import dash
from dash import dcc, html
from dash.dependencies import Input, Output
import pandas as pd
import plotly.express as px

# Load in the standard SHETRAN functions
import sys
sys.path.append("I:/SHETRAN_GB_2021/01_Scripts/Other/OFFLINE Generic Catchment Setup Script/")
import SHETRAN_Post_Simulation_Functions as sf

# --- Load your CSV --- CHANGE PATH AS REQUIRED ---
root = "S:/02 - Python Optimiser/02_Simulations/PhD Simulations/SHETRAN_GB_PyCal_GW - 43018 - test/"
df = pd.read_csv(os.path.join(root, "Optimisation_Outputs/Optimisation Report.csv"))
# ---

# --- List the files in the folders ---------------
root_files = os.listdir(root)
root_opt_files = os.listdir(os.path.join(root, 'Optimisation_Outputs'))

# --- Get the model start date from library file --
lib_path = [f for f in root_opt_files if 'LibraryFile' in f]
# If there is a library file in the optimisation folder, this will most probably have the correct start date.
if len(lib_path) > 0:
    simulation_start = sf.get_library_date(os.path.join(root, 'Optimisation_Outputs', lib_path[0]), start=True)
    print(f'Simulation start date taken from optimisation library file: {simulation_start}')
# If there is not then check in the root folder for the default simulation start date:
else:
    lib_path = [f for f in root_files if 'LibraryFile' in f]
    simulation_start = sf.get_library_date(os.path.join(root, lib_path[0]), start=True)
    print(f'Simulation start date taken from root library file: {simulation_start}')


# Get all parameter columns except sim number and performance
performance_cols = ['Flow_NSE', 'Flow_KGE', 'Level_RMSE', 'Level_Pearsons Coefficient', 'Level_KGE']
performance_cols = [c for c in df.columns if c in performance_cols]
param_cols = [col for col in df.columns if col not in ['Iteration'] + performance_cols]

# Crop the broken simulations:
df = df[df[performance_cols[0]] != -100]

app = dash.Dash(__name__)

app.layout = html.Div([
    html.H1("SHETRAN Optimisation Visualisation Tool"),

    html.H4("Use the button below to upload Optimisation_Report.csv:"),

    dcc.Upload(
        id='upload-data',
        children=html.Button('Upload CSV'),
        multiple=False
    ),

    html.Div(id='file-info'),

    html.Div([
        html.Label("X-axis Parameter"),
        dcc.Dropdown(id='x-param', options=[{'label': c, 'value': c} for c in param_cols], value=param_cols[0]),
    ], style={'width': '30%', 'display': 'inline-block'}),

    html.Div([
        html.Label("Y-axis Parameter"),
        dcc.Dropdown(id='y-param', options=[{'label': c, 'value': c} for c in param_cols], value=param_cols[1]),
    ], style={'width': '30%', 'display': 'inline-block'}),

    html.Div([
        html.Label("Point Colour"),
        dcc.Dropdown(id='point-colour', options=[{'label': c, 'value': c} for c in performance_cols],
                     value=performance_cols[0]),
    ], style={'width': '30%', 'display': 'inline-block'}),

    dcc.Graph(id='scatter-plot'),

    # html.Div([
    #     html.Label("Test"),
    #     dcc.Dropdown(id="dropdown", options=[{"label": x, "value": x} for x in folders],
    #                  value=folders[0]),
    # ], style={'width': '50%', 'display': 'inline-block'}),

    html.H2("Catchment Timeseries"),

    html.Div([
        # html.Label("Time_Series_Flow"),
        dcc.Dropdown(id='sim-no', options=[{'label': c, 'value': c} for c in [str(a) for a in range(len(df))]],
                     value='1'),
    ], style={'width': '100%', 'display': 'inline-block'}),

    html.Div([dcc.Graph(id='timeseries-plot-sw')], style={'width': '50%', 'display': 'inline-block'}),
    html.Div([dcc.Graph(id='timeseries-plot-gw')], style={'width': '50%', 'display': 'inline-block'}),

])

# @app.callback(
#     Output('root-path', 'value'),
#     Input('upload-data', 'value')
# )
# def set_root_path(upload_data):
#     root = upload_data
#     return root

@app.callback(
    Output('scatter-plot', 'figure'),
    Input('x-param', 'value'),
    Input('y-param', 'value'),
    Input('point-colour', 'value')
)
def update_graph(x_param, y_param, point_colour):
    fig = px.scatter(df, x=x_param, y=y_param, color=point_colour, hover_data=['Iteration'],
                     labels={
                         x_param: x_param.replace('_', ' ').title().replace('M/Day', 'm/day'),
                         y_param: y_param.replace('_', ' ').title().replace('M/Day', 'm/day'),
                         point_colour: point_colour.replace('_', ' ').title().replace('M/Day', 'm/day').replace('Rmse', 'RMSE').replace('Kge', 'KGE').replace('Nse', 'NSE'),
                         'Iteration': 'Simulation Number'
                     },
                     # text='Iteration',
                     color_continuous_scale='Viridis', title="Model Performance")
    return fig


@app.callback(
    Output('timeseries-plot-sw', 'figure'),
    # Input('root', 'value'),  # root-path
    Input('sim-no', 'value')
)
def update_timeseries(sim_no):
    # sim_df = pd.read_csv(f'{root}output_43018_discharge_sim_regulartimestep_No{sim_no}.txt')
    # print(sim_no)
    # print(sim_df)
    files = []
    files.extend([os.path.join(root, f) for f in root_files])
    files.extend([os.path.join(root, 'Optimisation_Outputs', f) for f in root_opt_files])
    files = [f for f in files if 'NRFA' in f]

    paths = {
        'NRFA Flow': files[0],
        'SHETRAN Flow': os.path.join(root, 'Optimisation_Outputs',
                                     f'output_43018_discharge_sim_regulartimestep_No{sim_no}.txt')
    }
    # print(paths)

    fig = sf.plot_flow_datasets(paths, sim_start_date=simulation_start)

    return fig


@app.callback(
    Output('timeseries-plot-gw', 'figure'),
    # Input('root', 'value'),  # root-path
    Input('sim-no', 'value')
)
def update_timeseries(sim_no):
    # sim_df = pd.read_csv(f'{root}output_43018_discharge_sim_regulartimestep_No{sim_no}.txt')
    # print(sim_no)
    # print(sim_df)

    # files = os.listdir(root)
    files = [f for f in root_files if 'GW' in f]
    files = [f for f in files if '.csv' in f]
    gw_file = os.path.join(root, files[0])

    paths = {
        'GW Level': gw_file,
        'SHETRAN Flow': os.path.join(root, 'Optimisation_Outputs',
                                     f'output_43018_GWlevel_sim_regulartimestep_No{sim_no}.txt')
    }
    # print(paths)

    fig = sf.plot_groundwater_level_datasets(paths, sim_start_date=simulation_start)
    fig.update_layout(title='Groundwater Levels')

    return fig

if __name__ == '__main__':
    app.run_server(debug=True)

