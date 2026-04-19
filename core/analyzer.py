"""Core analysis functions extracted and refactored for production use.
These functions are intentionally documented and split for readability.
"""
from typing import Dict, Any
import pandas as pd

from ..config import (
    IS_SLICED_PLUGIN_TRUE_REGEX, IS_SLICED_PLUGIN_FALSE_REGEX,
    STARTED_COPYING_SCRIPT_FILES_REGEX, STARTING_SCRIPT_EXECUTION_ON_SPARK_REGEX,
    BEGINNING_SLICING_INPUTS_REGEX, DONE_SLICING_INPUTS_REGEX,
    ALL_EXECUTORS_RUNNING_REGEX, SLICED_EXECUTION_DONE_REGEX,
    FINISHED_SCRIPT_EXECUTION_ON_SPARK_REGEX, PROCESSING_RESULT_FOR_PYTHON_SCRIPT_REGEX,
    TOTAL_OUTPUT_ROWS_PROCESSED_REGEX, BEGINNING_UNSLICED_PLUGIN_EXECUTION_REGEX, UNSLICED_EXECUTION_DONE_REGEX,
    UNSLICED_FALLBACK, PLUGIN_END_REGEX, PLUGIN_START_REGEX, PROCEDURE_START_REGEX, PROCEDURE_END_REGEX, PROCEDURE_CODE_START_REGEX, PROCEDURE_CODE_END_REGEX,
    IBPL_STARTED_COMPUTATION_REGEX, IBPL_FINISHED_COMPUTATION_REGEX, IBPL_INVOCATIONS_EXECUTIONS_REGEX
)
from ..utils import search_regex, pairwise_sum


def analyze_plugin_logs(plugin_df: pd.DataFrame, plugin_start_time: pd.Timestamp, plugin_end_time: pd.Timestamp,
                        parent_procedure_duration: pd.Timedelta, plugin_instance=None, procedure_range=None, debug=False) -> Dict[str, Any]:
    """Analyze lifecycle events for a single plugin instance and return a structured result.

    The implementation mirrors the prior analyzer but is organized clearly with fallbacks.
    """
    results = {
        'Plugin Start Time': (plugin_start_time + pd.Timedelta(hours=5, minutes=30)).strftime('%b %d, %Y @ %H:%M:%S') if plugin_start_time else None,
        'Plugin End Time': (plugin_end_time + pd.Timedelta(hours=5, minutes=30)).strftime('%b %d, %Y @ %H:%M:%S') if plugin_end_time else None,
        'Plugin Duration': plugin_end_time - plugin_start_time if plugin_start_time and plugin_end_time else pd.Timedelta(0),
        'Read from LS': pd.Timedelta(0),
        'Copy to Spark': pd.Timedelta(0),
        'Pre-slicing overhead': pd.Timedelta(0),
        'Slicing': pd.Timedelta(0),
        'Pre-execution overhead': pd.Timedelta(0),
        'Execution': pd.Timedelta(0),
        'Post-execution overhead': pd.Timedelta(0),
        'Copy from Spark': pd.Timedelta(0),
        'Write to LS': pd.Timedelta(0),
        'Output Rows Processed': 0,
        'Slice Mode': 'Unknown'
    }

    # Determine plugin display name for debug messages (kept minimal here)
    plugin_display_name = None
    if 'Plugin Name' in plugin_df.columns and not plugin_df.empty:
        plugin_display_name = plugin_df['Plugin Name'].iloc[0]

    # 1) Determine slice mode via explicit flags first
    is_sliced = False
    for _, row in plugin_df.iterrows():
        message = row['Message']
        if search_regex(message, IS_SLICED_PLUGIN_TRUE_REGEX):
            is_sliced = True
            results['Slice Mode'] = 'Sliced'
            break
        if search_regex(message, IS_SLICED_PLUGIN_FALSE_REGEX):
            results['Slice Mode'] = 'Unsliced'
            break

    # 2) If still unknown, infer from lifecycle events
    if results['Slice Mode'] == 'Unknown':
        for _, row in plugin_df.iterrows():
            message = row['Message']
            if (search_regex(message, BEGINNING_SLICING_INPUTS_REGEX) or search_regex(message, DONE_SLICING_INPUTS_REGEX)
                or search_regex(message, ALL_EXECUTORS_RUNNING_REGEX) or search_regex(message, SLICED_EXECUTION_DONE_REGEX)):
                is_sliced = True
                results['Slice Mode'] = 'Sliced'
                break
            if (search_regex(message, BEGINNING_UNSLICED_PLUGIN_EXECUTION_REGEX) or search_regex(message, UNSLICED_EXECUTION_DONE_REGEX)):
                results['Slice Mode'] = 'Unsliced'
                break

    # 3) Collect lifecycle timestamps
    if is_sliced:
        # Sliced lifecycle collection
        started_copying = []
        starting_exec = []
        beginning_slicing = []
        done_slicing = []
        all_executors = []
        sliced_done = []
        finished_exec = []
        processing_results = []
        # unsliced fallback candidates
        beginning_unsliced = []
        unsliced_done = []

        for _, row in plugin_df.iterrows():
            msg = row['Message']
            ts = row['Timestamp']
            if search_regex(msg, STARTED_COPYING_SCRIPT_FILES_REGEX):
                started_copying.append(ts)
            elif search_regex(msg, STARTING_SCRIPT_EXECUTION_ON_SPARK_REGEX):
                starting_exec.append(ts)
            elif search_regex(msg, BEGINNING_SLICING_INPUTS_REGEX):
                beginning_slicing.append(ts)
            elif search_regex(msg, DONE_SLICING_INPUTS_REGEX):
                done_slicing.append(ts)
            elif search_regex(msg, ALL_EXECUTORS_RUNNING_REGEX):
                all_executors.append(ts)
            elif search_regex(msg, SLICED_EXECUTION_DONE_REGEX):
                sliced_done.append(ts)
            elif search_regex(msg, FINISHED_SCRIPT_EXECUTION_ON_SPARK_REGEX):
                finished_exec.append(ts)
            elif search_regex(msg, PROCESSING_RESULT_FOR_PYTHON_SCRIPT_REGEX):
                processing_results.append(ts)
            elif search_regex(msg, BEGINNING_UNSLICED_PLUGIN_EXECUTION_REGEX):
                beginning_unsliced.append(ts)
            elif search_regex(msg, UNSLICED_EXECUTION_DONE_REGEX):
                unsliced_done.append(ts)

        # Compute Read from LS and Copy to Spark
        if started_copying:
            results['Read from LS'] = max(pd.Timedelta(0), started_copying[0] - plugin_start_time)
        results['Copy to Spark'] = pairwise_sum(started_copying, starting_exec)

        # Pre-slicing overhead and slicing
        results['Pre-slicing overhead'] = pairwise_sum(starting_exec, beginning_slicing)
        results['Slicing'] = pairwise_sum(beginning_slicing, done_slicing)

        # Pre-exec: primary uses done_slicing -> all_executors; fallback to starting_exec -> beginning_unsliced
        pre_exec = pd.Timedelta(0)
        if all_executors and done_slicing:
            # for each all_exec, pair to nearest done_slicing <= it
            done_sorted = sorted(done_slicing)
            for a in sorted(all_executors):
                cands = [d for d in done_sorted if d <= a]
                if cands:
                    last_done = cands[-1]
                    dur = a - last_done
                    if dur > pd.Timedelta(0):
                        pre_exec += dur
        if pre_exec == pd.Timedelta(0) and starting_exec and beginning_unsliced:
            pre_exec = pairwise_sum(starting_exec, beginning_unsliced)
        results['Pre-execution overhead'] = pre_exec

        # Execution: primary all_executors -> sliced_done; fallbacks to unsliced signals
        exec_total = pairwise_sum(all_executors, sliced_done)
        if exec_total == pd.Timedelta(0):
            if all_executors and unsliced_done:
                exec_total = pairwise_sum(all_executors, unsliced_done)
            if exec_total == pd.Timedelta(0) and beginning_unsliced and unsliced_done:
                exec_total = pairwise_sum(beginning_unsliced, unsliced_done)
        results['Execution'] = exec_total

        # Post-execution: sliced_done -> finished_exec; fallback sliced_done or unsliced_done -> finished_exec
        post_total = pairwise_sum(sliced_done, finished_exec)
        if post_total == pd.Timedelta(0) and unsliced_done:
            post_total = pairwise_sum(unsliced_done, finished_exec)
        results['Post-execution overhead'] = post_total

        # Copy from Spark and Write to LS
        results['Copy from Spark'] = pairwise_sum(finished_exec, processing_results)
        if processing_results and plugin_end_time:
            last_proc = max(processing_results)
            if plugin_end_time > last_proc:
                results['Write to LS'] = plugin_end_time - last_proc

    else:
        # Unsliced lifecycle (kept compact and similar to previous logic)
        started_copying = []
        starting_exec = []
        beginning_unsliced = []
        unsliced_done = []
        finished_exec = []
        processing_results = []

        for _, row in plugin_df.iterrows():
            msg = row['Message']
            ts = row['Timestamp']
            if search_regex(msg, STARTED_COPYING_SCRIPT_FILES_REGEX):
                started_copying.append(ts)
            elif search_regex(msg, STARTING_SCRIPT_EXECUTION_ON_SPARK_REGEX):
                starting_exec.append(ts)
            elif search_regex(msg, BEGINNING_UNSLICED_PLUGIN_EXECUTION_REGEX):
                beginning_unsliced.append(ts)
            elif search_regex(msg, UNSLICED_EXECUTION_DONE_REGEX):
                unsliced_done.append(ts)
            elif search_regex(msg, FINISHED_SCRIPT_EXECUTION_ON_SPARK_REGEX):
                finished_exec.append(ts)
            elif search_regex(msg, PROCESSING_RESULT_FOR_PYTHON_SCRIPT_REGEX):
                processing_results.append(ts)

        if started_copying:
            results['Read from LS'] = max(pd.Timedelta(0), started_copying[0] - plugin_start_time)
        results['Copy to Spark'] = pairwise_sum(started_copying, starting_exec)
        results['Pre-execution overhead'] = pairwise_sum(starting_exec, beginning_unsliced)

        # Execution supports a fallback heuristic if UNSLICED_FALLBACK is enabled in config
        exec_total = pairwise_sum(beginning_unsliced, unsliced_done)
        if exec_total == pd.Timedelta(0) and UNSLICED_FALLBACK:
            # try pairing to finished_exec or plugin end as last resort
            exec_total = pairwise_sum(beginning_unsliced, finished_exec)
            if exec_total == pd.Timedelta(0) and plugin_end_time:
                # single-element pairing to plugin end may be useful
                exec_total = pairwise_sum(beginning_unsliced, [plugin_end_time])
        results['Execution'] = exec_total
        results['Post-execution overhead'] = pairwise_sum(unsliced_done, finished_exec)
        results['Copy from Spark'] = pairwise_sum(finished_exec, processing_results)
        if processing_results and plugin_end_time:
            last_proc = max(processing_results)
            if plugin_end_time > last_proc:
                results['Write to LS'] = plugin_end_time - last_proc

    # Extract Output Rows Processed
    for _, row in plugin_df.iterrows():
        match = search_regex(row['Message'], TOTAL_OUTPUT_ROWS_PROCESSED_REGEX)
        if match:
            try:
                results['Output Rows Processed'] = int(match[0])
            except Exception:
                pass
            break

    return results


def analyze_procedure_logs(procedure_df: pd.DataFrame, procedure_start_time: pd.Timestamp, procedure_end_time: pd.Timestamp,
                           procedure_name=None, debug=False) -> Dict[str, Any]:
    """Analyze logs for a procedure, discover plugin intervals and compute aggregated durations.

    This function preserves the original behaviour and returns a dictionary similar to the previous version.
    """
    analysis_results = {
        'Procedure Code Execution Duration': pd.Timedelta(0),
        'Plugin Duration': pd.Timedelta(0),
        'IBPL Duration': pd.Timedelta(0),
        'Incremental Plan Duration': pd.Timedelta(0),
        'Write to Disk Duration': pd.Timedelta(0),
        'Total Procedure Duration': pd.Timedelta(0),
        'Procedure Start Time': None,
        'Procedure End Time': None,
        'IBPL Queries': []
    }

    if procedure_start_time and procedure_end_time:
        analysis_results['Total Procedure Duration'] = procedure_end_time - procedure_start_time
        analysis_results['Procedure Start Time'] = (procedure_start_time + pd.Timedelta(hours=5, minutes=30)).strftime('%b %d, %Y @ %H:%M:%S')
        analysis_results['Procedure End Time'] = (procedure_end_time + pd.Timedelta(hours=5, minutes=30)).strftime('%b %d, %Y @ %H:%M:%S')

    # Plugin Duration and plugin discovery
    total_plugin_duration = pd.Timedelta(0)
    plugin_starts_by_instance = {}
    plugin_starts_by_name = {}
    all_plugin_analyses = []
    unmatched_end_events = []

    for _, row in procedure_df.iterrows():
        message = row['Message']
        ts = row['Timestamp']
        # Use configured regex for plugin start and end events
        start_match = search_regex(message, PLUGIN_START_REGEX)
        if start_match:
            instance_id = start_match[0]
            plugin_name = start_match[-1]
            plugin_starts_by_instance[instance_id] = {'name': plugin_name, 'start_time': ts}
            plugin_starts_by_name.setdefault(plugin_name, []).append({'instance': instance_id, 'start_time': ts, 'matched': False})

        end_match = search_regex(message, PLUGIN_END_REGEX)
        if end_match:
            # Attempt to match start; prefer instance-based match
            if len(end_match) >= 3:
                instance_id = end_match[0]
                plugin_name_from_end = end_match[1]
            elif len(end_match) == 2:
                instance_id = None
                plugin_name_from_end = end_match[0]
            else:
                instance_id = None
                plugin_name_from_end = end_match[0]

            start_time = None
            plugin_name = None
            if instance_id and instance_id in plugin_starts_by_instance:
                s = plugin_starts_by_instance.pop(instance_id)
                plugin_name = s['name']
                start_time = s['start_time']
                # mark matched in name list
                for entry in plugin_starts_by_name.get(plugin_name, []):
                    if entry['instance'] == instance_id and entry['start_time'] == start_time and not entry['matched']:
                        entry['matched'] = True
                        break
            else:
                if plugin_name_from_end in plugin_starts_by_name:
                    candidates = [e for e in plugin_starts_by_name[plugin_name_from_end] if not e['matched'] and e['start_time'] <= ts]
                    if candidates:
                        chosen = max(candidates, key=lambda e: e['start_time'])
                        chosen['matched'] = True
                        start_time = chosen['start_time']
                        plugin_name = plugin_name_from_end
                        if chosen.get('instance'):
                            plugin_starts_by_instance.pop(chosen['instance'], None)

            if start_time is None:
                unmatched_end_events.append({'end_event': end_match, 'timestamp': ts})
                continue

            duration_from_timestamps = ts - start_time
            total_plugin_duration += duration_from_timestamps
            # extract plugin df slice
            plugin_df_segment = procedure_df[(procedure_df['Timestamp'] >= start_time) & (procedure_df['Timestamp'] <= ts)]
            proc_range = f"{procedure_start_time} - {procedure_end_time}"
            plugin_analysis = analyze_plugin_logs(plugin_df_segment, start_time, ts, analysis_results['Total Procedure Duration'], debug=debug)
            plugin_analysis['Plugin Name'] = plugin_name
            all_plugin_analyses.append(plugin_analysis)

    analysis_results['Plugin Duration'] = total_plugin_duration
    analysis_results['Plugin Details'] = all_plugin_analyses

    # procedure code execution duration (respect procedure_name to avoid nested markers)
    proc_code_start = None
    proc_code_end = None
    for _, row in procedure_df.iterrows():
        m1 = search_regex(row['Message'], PROCEDURE_CODE_START_REGEX)
        m2 = search_regex(row['Message'], PROCEDURE_CODE_END_REGEX)
        if m1:
            try:
                if procedure_name is None or m1[0] == procedure_name:
                    proc_code_start = row['Timestamp']
            except Exception:
                proc_code_start = row['Timestamp']
        if m2:
            try:
                if procedure_name is None or m2[0] == procedure_name:
                    proc_code_end = row['Timestamp']
            except Exception:
                proc_code_end = row['Timestamp']

    if proc_code_start and proc_code_end:
        analysis_results['Procedure Code Execution Duration'] = proc_code_end - proc_code_start

    # IBPL
    if analysis_results['Procedure Code Execution Duration'] >= analysis_results['Plugin Duration']:
        analysis_results['IBPL Duration'] = analysis_results['Procedure Code Execution Duration'] - analysis_results['Plugin Duration']
    else:
        analysis_results['IBPL Duration'] = pd.Timedelta(0)

    # Incremental plan and write to disk
    inc_start = inc_end = None
    for _, row in procedure_df.iterrows():
        if search_regex(row['Message'], r"Started incremental plan"):
            inc_start = row['Timestamp']
        elif search_regex(row['Message'], r"Finished incremental plan"):
            inc_end = row['Timestamp']
    if inc_start and inc_end:
        analysis_results['Incremental Plan Duration'] = inc_end - inc_start

    write_to_disk_duration = analysis_results['Total Procedure Duration'] - analysis_results['Procedure Code Execution Duration'] - analysis_results['Incremental Plan Duration']
    if write_to_disk_duration > pd.Timedelta(0):
        analysis_results['Write to Disk Duration'] = write_to_disk_duration

    # Extract IBPL queries - process all rows to find started/finished pairs
    ibpl_computations = {}  # Maps computation_id to computation data
    proc_code_start_time = None
    proc_code_end_time = None
    
    # First pass: identify procedure code boundaries
    for _, row in procedure_df.iterrows():
        message = row['Message']
        m_start = search_regex(message, PROCEDURE_CODE_START_REGEX)
        m_end = search_regex(message, PROCEDURE_CODE_END_REGEX)
        if m_start:
            if procedure_name is None or m_start[0] == procedure_name:
                proc_code_start_time = row['Timestamp']
        if m_end:
            if procedure_name is None or m_end[0] == procedure_name:
                proc_code_end_time = row['Timestamp']
    
    # Extract IBPL computations by pairing start/finish events
    for idx, (_, row) in enumerate(procedure_df.iterrows()):
        message = row['Message']
        ts = row['Timestamp']
        
        # Start of computation
        start_match = search_regex(message, IBPL_STARTED_COMPUTATION_REGEX)
        if start_match:
            computation_id = start_match[0]
            # Extract query text from this row and following rows
            query_text = _extract_ibpl_query_text(procedure_df, idx)
            ibpl_computations[computation_id] = {
                'start_ts': ts,
                'query_text': query_text if query_text else '',
                'phase': None,
                'invocations': 0,
                'executions': 0
            }
        
        # Look for invocations/executions message
        inv_exec_match = search_regex(message, IBPL_INVOCATIONS_EXECUTIONS_REGEX)
        if inv_exec_match:
            # This message is found between start and finish, so find which computation it belongs to
            # by checking timestamps - find the most recent computation that hasn't finished yet
            for comp_id in ibpl_computations:
                comp_data = ibpl_computations[comp_id]
                if comp_data['start_ts'] <= ts and 'end_ts' not in comp_data:
                    comp_data['invocations'] = int(inv_exec_match[0])
                    comp_data['executions'] = int(inv_exec_match[1])
                    break
        
        # Finish of computation - now captures both ID and duration
        finish_match = search_regex(message, IBPL_FINISHED_COMPUTATION_REGEX)
        if finish_match:
            computation_id = finish_match[0]
            
            if computation_id in ibpl_computations:
                comp_data = ibpl_computations[computation_id]
                comp_data['end_ts'] = ts
                # Calculate duration from timestamps: finish_ts - start_ts
                comp_data['duration'] = ts - comp_data['start_ts']
                
                # If no query text was found in start, try to extract from this message
                if not comp_data['query_text']:
                    comp_data['query_text'] = _extract_ibpl_query_text(procedure_df, idx)
                
                # Determine phase
                if proc_code_end_time and ts < proc_code_end_time:
                    comp_data['phase'] = 'Procedure Code'
                else:
                    comp_data['phase'] = 'Incremental'
                
                # Only add if we have query text
                if comp_data['query_text']:
                    analysis_results['IBPL Queries'].append(comp_data)

    return analysis_results


def _extract_ibpl_query_text(df: pd.DataFrame, start_idx: int) -> str:
    """Extract query text from 'scope:(' to 'end scope;' starting at start_idx.
    
    Handles variations like:
    - scope:( or Scope:( (case-insensitive)
    - block scope:(
    - cartesian Scope:(
    """
    import re
    query_lines = []
    found_scope = False
    
    # Start from current row and look ahead
    for idx in range(start_idx, min(start_idx + 50, len(df))):
        message = str(df.iloc[idx]['Message'])
        
        # Check for any variation of scope:( (case-insensitive, with optional prefixes)
        if re.search(r'(cartesian\s+|block\s+)?scope\s*:\s*\(', message, re.IGNORECASE):
            found_scope = True
        
        if found_scope:
            query_lines.append(message)
            if 'end scope;' in message.lower():
                break
    
    # Join and extract the scope block
    full_text = ' '.join(query_lines)
    
    # Case-insensitive search for scope start and end
    scope_match = re.search(r'(cartesian\s+|block\s+)?scope\s*:\s*\(', full_text, re.IGNORECASE)
    if scope_match and 'end scope;' in full_text.lower():
        start_idx_pos = scope_match.start()
        end_match = re.search(r'end\s+scope\s*;', full_text, re.IGNORECASE)
        if end_match:
            end_idx_pos = end_match.end()
            extracted = full_text[start_idx_pos:end_idx_pos].strip()
            return extracted if extracted else ''
    
    return ''


def extract_ibpl_queries_from_segment(df_segment: pd.DataFrame, start_time: pd.Timestamp = None, 
                                      end_time: pd.Timestamp = None, procedure_name: str = None) -> list:
    """Extract and analyze IBPL queries from a dataframe segment.
    
    This function can be used for both procedure-linked and direct (non-procedure) IBPL analysis.
    
    Args:
        df_segment: DataFrame segment containing log entries
        start_time: Optional start time for determining 'Procedure Code' phase
        end_time: Optional end time for determining 'Procedure Code' vs 'Incremental' phase
        procedure_name: Optional procedure name for filtering (not used, kept for compatibility)
    
    Returns:
        List of IBPL query dictionaries with structure:
        {
            'query_text': str,
            'phase': str ('Procedure Code' or 'Incremental'),
            'duration': pd.Timedelta,
            'invocations': int,
            'executions': int
        }
    """
    ibpl_queries = []
    ibpl_computations = {}  # Maps computation_id to computation data
    
    # Try to identify procedure code boundaries if procedure df segment is passed
    proc_code_end_time = end_time  # Default: treat end_time as procedure code boundary
    
    for idx, (_, row) in enumerate(df_segment.iterrows()):
        message = row['Message']
        ts = row['Timestamp']
        
        # Start of computation
        start_match = search_regex(message, IBPL_STARTED_COMPUTATION_REGEX)
        if start_match:
            computation_id = start_match[0]
            query_text = _extract_ibpl_query_text(df_segment, idx)
            ibpl_computations[computation_id] = {
                'start_ts': ts,
                'query_text': query_text if query_text else '',
                'phase': None,
                'invocations': 0,
                'executions': 0
            }
        
        # Look for invocations/executions message
        inv_exec_match = search_regex(message, IBPL_INVOCATIONS_EXECUTIONS_REGEX)
        if inv_exec_match:
            # Find which computation this message belongs to
            for comp_id in ibpl_computations:
                comp_data = ibpl_computations[comp_id]
                if comp_data['start_ts'] <= ts and 'end_ts' not in comp_data:
                    comp_data['invocations'] = int(inv_exec_match[0])
                    comp_data['executions'] = int(inv_exec_match[1])
                    break
        
        # Finish of computation
        finish_match = search_regex(message, IBPL_FINISHED_COMPUTATION_REGEX)
        if finish_match:
            computation_id = finish_match[0]
            
            if computation_id in ibpl_computations:
                comp_data = ibpl_computations[computation_id]
                comp_data['end_ts'] = ts
                comp_data['duration'] = ts - comp_data['start_ts']
                
                if not comp_data['query_text']:
                    comp_data['query_text'] = _extract_ibpl_query_text(df_segment, idx)
                
                # Determine phase: if finish is before procedure code end, it's procedure code phase
                if proc_code_end_time and ts < proc_code_end_time:
                    comp_data['phase'] = 'Procedure Code'
                else:
                    comp_data['phase'] = 'Incremental'
                
                # Only add if we have query text
                if comp_data['query_text']:
                    ibpl_queries.append(comp_data)
    
    return ibpl_queries
