"""NWB loading for all supported data types (pavlovian, dynamic foraging, vr foraging).

Public entry point: load_nwb(). The data type is detected from the file layout
and, for two-asset sessions, from acquisition.acquisition_type.
"""
import json
import logging
from pathlib import Path

from aind_nwb_utils import NWBCombineIO
from hdmf_zarr import NWBZarrIO
from aind_pavlovian_data_utils import pavlovian_analysis as pa
from aind_pavlovian_data_utils.nwb_utils import create_df_trials
from aind_dynamic_foraging_data_utils import nwb_utils
from rachel_analysis_utils import nwb_utils as nwb_utils_rachel

import os
from aind_data_access_api.document_db import MetadataDbClient

logger = logging.getLogger(__name__)

# supported data types
PAVLOVIAN = "pavlovian"
DYNAMIC_FORAGING = "dynamic_foraging"
VR_FORAGING = "vr_foraging"


VR_FORAGING_ACQUISITION_TYPE = "AindVrForaging"
DYNAMIC_FORAGING_ACQUISITION_TYPE = "AindDynamicForaging"

FIBER_SUFFIXES = ("fib.nwb.zarr", "fiber.nwb.zarr")

def _get_v2_metadata_records(record_ids):
    """Fetch full metadata records from docDB v2 only. Missing IDs are skipped."""
    client = MetadataDbClient(
        host=os.getenv("DOCDB_HOST", "api.allenneuraldynamics.org"),
        database="metadata_index",
        collection="data_assets",
        version="v2",
    )
    metadata_records = []
    for record_id in record_ids:
        records = client.retrieve_docdb_records(filter_query={"_id": record_id})
        if not records:
            logging.warning(f"No v2 record found for id {record_id}. Skipping adding this")
            continue
        metadata_records.append(records[0])
    return metadata_records


def _get_acquisition_type(nwb_paths, use_attached_nwb, analysis_dispatch_inputs):
    """Return acquisition.acquisition_type, or None if it can't be found.

    Attached NWBs: read acquisition.json from the attached data asset folder
    (/data/<asset>/acquisition.json).
    Dispatched NWBs: read it from the docdb metadata record.
    """
    try:
        if use_attached_nwb:
            asset_dirs = {Path("/data") / Path(p).relative_to("/data").parts[0]
                          for p in nwb_paths}
            for asset_dir in sorted(asset_dirs):
                acq_file = asset_dir / "acquisition.json"
                if acq_file.exists():
                    with open(acq_file) as f:
                        acq_type = json.load(f).get("acquisition_type")
                    logger.info(f"acquisition_type from {acq_file}: {acq_type}")
                    return acq_type
            logger.warning(f"no acquisition.json found in {sorted(asset_dirs)}")
            return None
        metadata = _get_v2_metadata_records(analysis_dispatch_inputs.docdb_record_id)
        acq_type = (metadata[0].get("acquisition") or {}).get("acquisition_type")
        logger.info(f"acquisition_type from docdb metadata: {acq_type}")
        return acq_type
    except Exception as e:
        logger.warning(f"could not get acquisition_type: {e}")
        return None


def _determine_data_type(nwb_paths, use_attached_nwb, analysis_dispatch_inputs):
    """Decide which data type this session is.

    Based on file paths (and acquisition_type when there are two assets):
       - behavior.nwb.zarr + fib/fiber.nwb.zarr:
           acquisition_type == AindDynamicForaging -> DYNAMIC_FORAGING
           otherwise                               -> PAVLOVIAN
       - single nwb named behavior_*.nwb           -> DYNAMIC_FORAGING
       - single nwb with no behavior_ prefix       -> VR_FORAGING
    """
    fiber_path = next((p for p in nwb_paths if p.endswith(FIBER_SUFFIXES)), None)
    behavior_path = next((p for p in nwb_paths if p.endswith("behavior.nwb.zarr")), None)
    if fiber_path and behavior_path:
        # pavlovian and dynamic foraging (with fiber) share the same file layout,
        # so acquisition_type is what tells them apart
        acq_type = _get_acquisition_type(
            nwb_paths, use_attached_nwb, analysis_dispatch_inputs)
        if acq_type == DYNAMIC_FORAGING_ACQUISITION_TYPE:
            return DYNAMIC_FORAGING
        return PAVLOVIAN

    nwb_files = [p for p in nwb_paths if p.endswith(".nwb")]
    if len(nwb_files) != 1:
        raise ValueError(f"Expected exactly 1 .nwb file, got {nwb_paths}")
    if Path(nwb_files[0]).name.startswith("behavior_"):
        return DYNAMIC_FORAGING
    return VR_FORAGING


def _load_combined_nwb(nwb_paths):
    """Combine the behavior and fiber NWBs (*behavior.nwb.zarr + *fib.nwb.zarr or *fiber.nwb.zarr)
    into a single nwb. Used by any data type that has separate behavior and
    fiber assets."""
    fiber_path = next((p for p in nwb_paths if p.endswith(FIBER_SUFFIXES)), None)
    behavior_path = next((p for p in nwb_paths if p.endswith("behavior.nwb.zarr")), None)
    if not (fiber_path and behavior_path):
        raise RuntimeError(
            f"Combined loading requires both *behavior.nwb.zarr and *fib.nwb.zarr (or *fiber.nwb.zarr), got {nwb_paths}"
        )
    logger.info(f"loading {fiber_path}")
    logger.info(f"loading {behavior_path}")
    with NWBCombineIO(behavior_path, [fiber_path]) as (nwbfile, main_io):
        nwbfile = main_io.read()
    return nwbfile


def _load_pavlovian_nwb(nwb_paths, preprocessing):
    """Combine the behavior and fiber NWBs and attach pavlovian dataframes."""
    nwbfile = _load_combined_nwb(nwb_paths)
    df_events, df_fip, meta = pa.load_pavlovian_dfs(nwbfile, preprocessing=preprocessing)
    nwb = nwbfile
    nwb.df_fip = df_fip
    nwb.df_trials = create_df_trials(nwbfile)
    nwb.df_events = df_events
    nwb.meta = meta
    return nwb


def _load_vr_foraging_nwb(nwb_paths):
    """temporary load vr foraging nwb for misconnect checks"""
    errors = {}
    for location in nwb_paths:
        logger.info(f"loading {location}")
        try:
            with NWBZarrIO(location, 'r') as io:
                nwb = io.read()
            df_fip = nwb_utils.create_df_fip(nwb, adjust_time = False)
            # zero timestamps to the first FIP sample as a hack.
            df_fip["timestamps"] = df_fip["timestamps"] - df_fip["timestamps"].iloc[0]
            nwb.df_fip = df_fip
        except Exception as e:
            logger.warning(f"failed to load/attach {location}: {e}")
            errors[location] = e
            continue
        else:
            logger.info(f"successfully loaded {location}")
            return nwb
 
    raise RuntimeError(
        f"Failed to load a usable NWB from any of {nwb_paths}. Errors: {errors}"
    )




def _load_dynamic_foraging_nwb(nwb_paths):
    """Load a dynamic foraging nwb.

    If there are separate behavior + fiber assets, combine them and attach only df_fip.
    Otherwise try each path in nwb_paths (in order) until one loads and attaches
    successfully. Raises RuntimeError with all collected errors if every path fails."""
    has_fiber = any(p.endswith(FIBER_SUFFIXES) for p in nwb_paths)
    has_behavior = any(p.endswith("behavior.nwb.zarr") for p in nwb_paths)
    if has_fiber and has_behavior:
        # combined behavior + fiber asset: only df_fip is attached
        nwb = _load_combined_nwb(nwb_paths)
        nwb.df_fip = nwb_utils.create_df_fip(nwb)
        return nwb

    errors = {}
    for location in nwb_paths:
        logger.info(f"loading {location}")
        try:
            with NWBZarrIO(location, 'r') as io:
                nwbfile = io.read()
            nwb = nwb_utils_rachel.attach_dfs(nwbfile)
        except Exception as e:
            logger.warning(f"failed to load/attach {location}: {e}")
            errors[location] = e
            continue
        else:
            logger.info(f"successfully loaded {location}")
            return nwb
 
    raise RuntimeError(
        f"Failed to load a usable NWB from any of {nwb_paths}. Errors: {errors}"
    )


def load_nwb(nwb_paths, use_attached_nwb, analysis_dispatch_inputs, preprocessing):
    """Detect the data type and load the matching NWB.

    Returns (nwb, data_type).
    """
    data_type = _determine_data_type(
        nwb_paths, use_attached_nwb, analysis_dispatch_inputs)
    logger.info(f"data type: {data_type}")

    if data_type == PAVLOVIAN:
        nwb = _load_pavlovian_nwb(nwb_paths, preprocessing)
    elif data_type == DYNAMIC_FORAGING:
        nwb = _load_dynamic_foraging_nwb(nwb_paths)
    elif data_type == VR_FORAGING:
        nwb = _load_vr_foraging_nwb(nwb_paths)
    else:
        raise ValueError(f"Unknown data type: {data_type}")
    return nwb, data_type
