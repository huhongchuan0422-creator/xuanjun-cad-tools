"""Offline safety requirements test ONLY. No PLC wiring or live outputs."""
from itertools import product
from pathlib import Path
import json
# Independent limit and transfer confirmations would have to be supplied
# and validated on the target machine. Pressure alone is not force proof.
inputs='near_pressure far_pressure top_pressure near_lock far_lock top_near_lock top_far_lock near_preload far_preload top_loads four_lands guards stop_chain'.split()
def evaluate(state,tripped,acknowledge=False,request=False):
    fault=not all(state)
    allow=request and not fault and not tripped and not acknowledge
    if fault:tripped=True
    elif acknowledge and not request:tripped=False
    return allow,tripped
good=[True]*len(inputs)
tested=0
for state in product((True,False),repeat=len(inputs)):
    allow,latch=evaluate(state,False,request=True)
    assert allow==all(state)
    if not all(state):
        assert latch
        assert evaluate(good,latch,request=True)==(False,True)
        assert evaluate(good,latch,acknowledge=True,request=True)==(False,True)
        assert evaluate(good,latch,acknowledge=True)==(False,False)
        assert evaluate(state,True,acknowledge=True)==(False,True)
        tested+=1
Path('out/fault-requirements.json').write_text(json.dumps(dict(inputs=inputs,fault_rejection_cases=tested,truth_rows=tested+1,hardware_tested=False,automatic_restart=False,release=False,limits='Abstract truth table only. No response time, diagnostics coverage, stuck-high, hardware stop or stored energy validation.')))
