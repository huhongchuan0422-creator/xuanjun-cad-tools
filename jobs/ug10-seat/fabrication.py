"""Consolidate stationary manufactured blanks. Never fuse a sliding interface."""
import json
def finish(tag,stock,out):
    result=dict(stock)
    records=[]
    def combine(root,*others):
        keys=(root,)+others
        blocks=[result[k] for k in keys]
        total=sum(p.Volume() for p in blocks)
        fused=blocks[0].fuse(*blocks[1:]).clean()
        assert len(fused.Solids())==1 and fused.isValid(),keys
        body=fused.Solids()[0];delta=abs(body.Volume()-total)
        # A union of positive-volume solids preserves total volume only if
        # the input interiors are disjoint. Check extrema separately.
        b=body.BoundingBox();bounds=[s.BoundingBox() for s in blocks]
        err=max(abs(getattr(b,t+f)-fn(getattr(q,t+f) for q in bounds)) for t in 'xyz' for f,fn in [('min',min),('max',max)])
        assert delta<.001 and err<.001,(keys,delta,err)
        for k in others:del result[k]
        result[root]=body
        records.append(dict(item=root,segments=keys,volume_error_mm3=delta,extent_error_mm=err))
    if tag=='part':
        for k in ('A1','A2','A3','S4'):
            combine(k+'_BRIDGE',k+'_ARM_FOOT',k+'_LEFT',k+'_RIGHT')
            combine(k+'_POST',k+'_FOOT',k+'_BUSH')
        for k in ('B1','B2','C1'):
            combine(k+'_REST',k+'_FOOT')
    if tag=='seat':
        # During actuation the round rod support remains a coaxial occupied
        # volume. The keyed spigot is a continuation of the same spindle.
        for k in ('SF_A1P','SF_A2P','SF_A3P'):
            combine(k+'_ROD',k+'_AXLE')
        for k in ('SF_A1P','SF_A2P'):
            combine(k+'_RISER',k+'_FOOT')
        for k in ('SF_A3P','SF_A3'):
            combine(k+'_BRIDGE',k+'_TOWER',k+'_FOOT')
        for k in ('SF_A1','SF_A2'):
            combine(k+'_COLUMN',k+'_FOOT',k+'_TOP')
        for k in ('SF_B1','SF_B2','SF_C1'):
            combine(k+'_COLUMN',k+'_FOOT',k+'_HEAD')
    if tag=='staged':
        for name in list(stock):
            if name.endswith('_tower'):
                root=name[:-6]
                combine(name,root+'_foot',*([root+'_boss'] if root+'_boss' in result else []))
        for k in ('Rail0','Rail1'):
            combine(k+'_pivot',k+'_retainer')
            combine(k+'_screw',k+'_press')
    if records:
        (out/(tag+'-blanks.json')).write_text(json.dumps(dict(release=False,before=len(stock),after=len(result),blanks=records,limits='Integral blank candidates. Original sections used in the local beam and motion models. No movable pair is merged. Does not establish manufacturing method, tolerances or tool reach.'),indent=2))
    return result
