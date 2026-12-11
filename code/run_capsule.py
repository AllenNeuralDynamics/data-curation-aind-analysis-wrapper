import os
import json
import logging
import glob
from pathlib import Path
 
from aind_data_schema.base import GenericModel
 
 
from analysis_pipeline_utils.analysis_dispatch_model import \
    AnalysisDispatchModel
 
from analysis_pipeline_utils.utils_analysis_wrapper import (
    run_analysis_jobs)
 
 
from data_curation_analysis_model import (DataCurationAnalysisOutputs,
                                    DataCurationAnalysisSpecification)
 

 
ANALYSIS_BUCKET = os.getenv("ANALYSIS_BUCKET")
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
 
# for analysis code
import numpy as np
import pandas as pd
from plots import data_curation_summary_plots
from load_nwb import load_nwb, PAVLOVIAN, DYNAMIC_FORAGING
import re
 
 
 
from dotenv import load_dotenv
 
# TODO: use pydantic settings instead
load_dotenv("settings.env")
 
# ======================================================================
# USER MUST EDIT THIS SECTION
#
# 1. Implement  your analysis specification and any output analysis model
# 2. Update the aliases below
#
# Do NOT modify any code outside this section except run_analysis().
# ======================================================================

def format_channel_dict_pp(channel_dict, preprocessing, df_fip, logger):
    """
    Build the preprocessing-suffixed channel dict, then filter out any keys
    that don't exist in df_fip['event'], logging a warning for each one dropped.

    Parameters
    ----------
    channel_dict : dict
        Original channel name -> value mapping.
    preprocessing : str
        analysis_parameters.preprocessing value (e.g. "raw", "poly", etc.)
    df_fip : pd.DataFrame
        nwb.df_fip, must have an 'event' column.
    logger : logging.Logger

    Returns
    -------
    dict
        Filtered channel_dict_pp containing only keys present in df_fip['event'].
    """
    if preprocessing == "raw":
        channel_dict_pp = dict(channel_dict)
    else:
        channel_dict_pp = {f"{k}_{preprocessing}": v for k, v in channel_dict.items()}

    valid_events = set(df_fip['event'].unique())
    missing_keys = [k for k in channel_dict_pp if k not in valid_events]
    for k in missing_keys:
        logger.warning(f"'{k}' not found in nwb.df_fip['event']; skipping from channel_dict_pp")

    return {k: v for k, v in channel_dict_pp.items() if k in valid_events}
 
 
AnalysisInputModel = DataCurationAnalysisSpecification
AnalysisOutputModel = DataCurationAnalysisOutputs
 
 
### USER EDITABLE FUNCTION WHERE ANALYSIS IS EXECUTED
def run_analysis(
    analysis_dispatch_inputs: AnalysisDispatchModel,
    analysis_parameters: AnalysisInputModel
) -> dict | None:
 
    # parse parameters and validate them
    channel_dict = analysis_parameters.channels
    # require keys of the form G|R|Iso followed by _ and a digit 0-4 (e.g. "G_0", "R_3", "Iso_2")
    pattern = re.compile(r"^(?:G|R|Iso)_[0-4]$")
    invalid = [k for k in channel_dict.keys() if not pattern.match(str(k))]
    if invalid:
        raise ValueError(f"Invalid channel keys (must match G/R/Iso_0-4): {invalid}")
    logger.info(f"Validated channel keys: {list(channel_dict.keys())}")
 
 
    # Execute analysis and write to results folder
    # using the passed parameters
    # Example of fetching metadata record from the dispatcher model:
    # Returns a list of records where each record is a dictionary with the metadata. Example below:
    #     metadata_records = get_metadata_for_records(analysis_dispatch_inputs)
    #     first_record = metadata_records[0]
    #     data_description = first_record["data_description"]
    nwb_paths = analysis_dispatch_inputs.file_location
    if analysis_parameters.use_attached_nwb:
        logger.info("Skipping dispatch job file, using attached NWBs")
        nwb_paths = sorted(
            set(glob.glob("/data/*/nwb/*.nwb"))
            | set(glob.glob("/data/behavior*/*.nwb.zarr"))
        )

    nwb, data_type = load_nwb(
        nwb_paths,
        analysis_parameters.use_attached_nwb,
        analysis_dispatch_inputs,
        analysis_parameters.preprocessing,
    )

    logger.info(f"loaded NWB : {nwb.session_id}")
    # plot locations
    plot_loc = '/results/individual_plots/'
    aggregate_loc = '/results/aggregate_results/'

    for path in [plot_loc, aggregate_loc]:
        if not os.path.exists(path):
            os.makedirs(path)

    session_id = nwb.session_id.replace("behavior_","")

    # data curation summary (all data types)
    channel_dict_pp = format_channel_dict_pp(
            channel_dict, analysis_parameters.preprocessing, nwb.df_fip, logger
        )
    df_data_curation_vals = data_curation_summary_plots.get_df_data_curation(nwb, channel_dict_pp)
    df_data_curation_vals.to_csv(f'{aggregate_loc}{session_id}.csv', index=False)

    # plots (not available for vr_foraging, or if df_events wasn't attached)
    if not hasattr(nwb, "df_events"):
        logger.info("nwb has no df_events, skipping plots")
    elif data_type in (PAVLOVIAN, DYNAMIC_FORAGING):
        pav_flag = data_type == PAVLOVIAN
        data_curation_summary_plots.plot_data_curation_plotly(nwb, channel_dict_pp, df_data_curation_vals, analysis_parameters.preprocessing,
             pav_flag, loc = plot_loc)
        data_curation_summary_plots.plot_data_curation(nwb, channel_dict_pp, df_data_curation_vals, analysis_parameters.preprocessing,
             pav_flag, loc = plot_loc)
    # save nwb so i can make lifetime plots later. a bit of a hack to get the ses_idx
    print(f"now saving {nwb.session_id}")
    nwb.df_fip = nwb.df_fip[::50]
    nwb.df_fip.to_parquet(f'{aggregate_loc}{session_id}_df_fip.parquet')

    print(f"save_complete")
 
    return {}
 
 
 
 
if __name__ == "__main__":
    run_analysis_jobs(
        analysis_input_model=AnalysisInputModel,
        analysis_output_model=AnalysisOutputModel,
        run_function=run_analysis
    )
 