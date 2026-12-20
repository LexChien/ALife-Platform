"""One finite pass of an abstract numbered-tile fixture, with a sealed observer projection."""
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import secrets
import shutil
import time

import numpy as np
from frozen import artificial_death as switch
from frozen.codec import state_hash
from frozen.journal import Journal
from frozen.lock import HeavyJobLock
from frozen.projection import Projection, json_bytes, seal_run, utc_now, write_new

EVIDENCE = Path(__file__).resolve().parent
PROJECT = EVIDENCE.parents[2]
HISTORY = PROJECT / 'runs/world2'
NUM_TILES = 12
LAST_TICK = 8
SEED = 20261205
BUDGET = 4 * 1024 * 1024
PROFILE = 'toy_tiles_v1'
SCOPE = '抽象編號圖塊 / numbered tiles only · 1 clock unit per tick'
STATUS = 'SYNTHETIC_ENGINEERING_ONLY'
REFERENCE_IDS = {item['id'] for item in json.loads((EVIDENCE/'old_http_before.json').read_text())}

def nbytes(p):
    return sum(f.stat().st_size for f in p.rglob('*') if f.is_file())

def save(p, obj):
    write_new(p, json_bytes(obj))

def main():
    assert platform.system() == 'Linux' and platform.machine() == 'aarch64'
    assert set(x.name for x in HISTORY.iterdir() if not x.name.startswith('.')) == REFERENCE_IDS
    assert shutil.disk_usage(EVIDENCE).free > 16 * BUDGET
    named = datetime.now().strftime('%Y%m%d_%H%M_toytiles_') + secrets.token_hex(4)
    destination = HISTORY/named
    work = EVIDENCE/('staging_' + named)
    assert work.parent.stat().st_dev == HISTORY.stat().st_dev
    assert not destination.exists() and not (EVIDENCE/'one_run.json').exists()
    with HeavyJobLock(PROJECT/'runs/HEAVY_JOB.lock', named):
        assert not destination.exists()
        started = utc_now()
        save(EVIDENCE/'one_run.json', {'run_id':named,'started_utc':started,'max_runs':1,'tick_limit':LAST_TICK})
        work.mkdir(exist_ok=False)
        src = work/'source_snapshot'
        src.mkdir()
        for f in sorted((EVIDENCE/'frozen').glob('*.py')):
            write_new(src/'frozen'/f.name, f.read_bytes())
        write_new(src/'run_toy_once.py', Path(__file__).read_bytes())
        rule = switch.normalize({'enabled':True,'label':switch.LABEL,'hazard_per_s':1/LAST_TICK})
        settings = {'tiles':NUM_TILES,'seed':SEED,'inclusive_last_tick':LAST_TICK,
                    'tick_unit':'dimensionless toy clock (one unit per step)',
                    'rule':rule, 'constants_origin':'arbitrary fixture constants',
                    'population_changes':'initial numbered tiles and artificial removals only',
                    'compatibility':'The observer exposes stationary tiles in its idle/arrested bucket.'}
        save(src/'toy_config.json',settings)
        file_hashes = {str(f.relative_to(src)):sha256(f.read_bytes()).hexdigest() for f in sorted(src.rglob('*')) if f.is_file()}
        identity = dict(schema_version='world2.v1',run_id=named,profile_id=PROFILE,model_scope=SCOPE)
        manifest = dict(identity,started_utc=started,created_at_utc=started,host=platform.node(),seed=SEED,
                        scientific_status=STATUS,config=settings,source_hashes=file_hashes,
                        enabled_processes=['artificial_simulated_death'], stop_condition='fixed_tick_limit_8',
                        logical_output_budget_bytes=BUDGET)
        save(work/'manifest.json',manifest)
        rng = np.random.default_rng(SEED)
        identifiers = [f'tile-{i:02d}' for i in range(1,NUM_TILES+1)]
        remaining = set(identifiers)
        last_event = 0
        status_map = {'artificial_simulated_death':switch.process_status_entry(rule),
                      'biological_death':{'enabled':False,'measurement_status':'NOT_APPLICABLE_TO_TILES'},
                      'outflow':{'enabled':False,'measurement_status':'NOT_APPLICABLE_TO_TILES'}}
        with Journal(work/'journal.sqlite3') as journal:
            projector = Projection(work,named)
            try:
                for tick in range(LAST_TICK+1):
                    event_ids = identifiers if tick==0 else sorted(switch.select_deaths(rule, sorted(remaining), 1, rng))
                    if tick:
                        assert set(event_ids) <= remaining
                        remaining.difference_update(event_ids)
                    events=[]
                    for ident in event_ids:
                        last_event+=1
                        payload={'classification':'ARTIFICIAL_TEST_RULE' if tick else 'SYNTHETIC_FIXTURE',
                                 'artificial_test_rule':bool(tick),'biological_death':False}
                        events.append(dict(schema_version='world2.v1',run_id=named,event_seq=last_event,
                                           commit_seq=tick,tick=tick,sim_time_s=tick,id=ident,parent_id=None,
                                           lineage_id=ident,type='simulated_death' if tick else 'founder',
                                           cause='artificial_test_rule' if tick else 'toy_initialization',payload=payload))
                    counts={'alive':len(remaining),'founders_total':NUM_TILES,'simulated_deaths_total':NUM_TILES-len(remaining),
                            'growing':0,'arrested':len(remaining),'daughter_births_total':0,'divisions_total':0,
                            'division_parent_retired_total':0,'biological_deaths_total':0,'outflow_total':0}
                    assert counts['alive']+counts['simulated_deaths_total']==NUM_TILES
                    wall=utc_now()
                    terminal=tick==LAST_TICK
                    reason='fixed_tick_limit_8' if terminal else None
                    state_status='STOPPED' if terminal else 'RUNNING'
                    science={'schema':'toy_tiles.v1','tick':tick,'live_ids':sorted(remaining),
                             'counts':counts,'rng_state':rng.bit_generator.state}
                    digest=state_hash(science)
                    common=dict(identity,commit_seq=tick,tick=tick,sim_time_s=tick,state_hash=digest,
                                wall_time=wall,status=state_status,reason=reason,process_status=status_map)
                    tiles=[dict(id=ident,lineage_id=ident,parent_id=None,gen=0,x=i%4,y=i//4,
                                growth_state='arrested') for i,ident in enumerate(identifiers) if ident in remaining]
                    snapshot=dict(common,seq=tick,last_event_seq=last_event,scientific_status=STATUS,
                                  coupling_status='toy_only',organisms=tiles,grid={'w':4,'h':3},
                                  coordinate_system={'classification':'DISPLAY','unit':'tile slot'},counts=counts,
                                  population_cap=NUM_TILES,tick_seconds=1)
                    state=dict(commit_seq=tick,last_event_seq=last_event,state_hash=digest,scientific=science,
                               snapshot=snapshot,status=state_status,reason=reason)
                    metric=dict(common,**counts,simulated_deaths_delta=len(event_ids) if tick else 0,
                                daughter_births_delta=0,division_parent_retired_delta=0,divisions_delta=0,
                                biological_deaths_delta=0,outflow_delta=0,steps_per_s=None,commit_ms=None)
                    journal.commit(state, events, metric)
                    projector.publish(snapshot,[metric],events)
                    if tick<LAST_TICK:
                        assert nbytes(work)<BUDGET//2
                        time.sleep(0.15)
                ended=wall
                save(work/'STOPPED',dict(status='STOPPED',reason=reason,run_id=named,commit_seq=LAST_TICK,ended_utc=ended))
                write_new(work/'run.log',f'{started} START {named} (12 numbered tiles)\n{ended} STOP {reason}\n'.encode())
                assert journal.head()['state_hash']==digest
                seal_run(work,state,journal,projector)
            finally:
                projector.close()
        assert nbytes(work)<BUDGET
        assert not destination.exists()
        # The application-wide writer lock protects admission; publish only the completed directory.
        os.rename(work,destination)
        print(json.dumps(dict(run_id=named,started_utc=started,ended_utc=ended,reason=reason,
                              **counts,ticks=LAST_TICK,events=last_event,bytes=nbytes(destination)),sort_keys=True))

if __name__=='__main__':
    main()
