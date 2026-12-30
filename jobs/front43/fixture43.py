"""Nominal contact tooling for each accepted R43 product patch. Units mm."""
import json
import math
import numpy as np


def build(cq, tag, study, report, out):
    side = tag == 'part'
    z = np.array([0., -1., 0.] if side else [0., 0., 1.])
    ex = np.array([1.,0.,0.])
    ey = np.cross(z, ex)
    thickness = dict(part=22., seat=24., staged=20., tube=24.)[tag]
    table = study['table']
    plate = table.BoundingBox()
    face = -plate.ymin if side else plate.zmax
    all_parts, rows, bases, cuts = {}, [], [], []

    def xyz(p):
        return tuple(map(float,p))

    def unit(d):
        d = np.asarray(d,float)
        if not math.isclose(float(np.linalg.norm(d)), 1., abs_tol=1e-5):
            raise ValueError('invalid direction')
        return d/np.linalg.norm(d)

    def solid(q):
        bodies = q.clean().Solids()
        if len(bodies)!=1 or bodies[0].Volume() <= 0 or not bodies[0].isValid():
            raise ValueError('invalid or disconnected body')
        return bodies[0]

    def box(origin, u,v,w, a,b,c,d,e,f):
        plane = cq.Plane(origin=xyz(origin+a*u+c*v+e*w),xDir=xyz(u),normal=xyz(w))
        if np.dot(np.cross(u,v),w)<.99999:
            raise ValueError('coordinate frame')
        return cq.Workplane(plane).box(b-a,d-c,f-e,centered=(False,False,False)).val()

    def cyl(p, direction, start,end,r):
        return cq.Solid.makeCylinder(r,end-start,xyz(p+start*direction),xyz(direction))

    def bolt(p,bearing,entry,tip):
        # Nominal pitch cylinders. Drilling and tapping are manufacturing operations.
        shank = cyl(p,z,bearing-8,bearing,6.5).fuse(cyl(p,z,bearing,entry,4),
                                                   cyl(p,z,entry,tip,3.594))
        pl = cq.Plane(origin=xyz(p+(bearing-8.5)*z),xDir=xyz(ex),normal=xyz(z))
        key = cq.Workplane(pl).polygon(6,6/math.cos(math.pi/6)).extrude(4.5).val()
        return solid(shank.cut(key))

    def rounded(p,d,r,end):
        cap=cq.Solid.makeSphere(r,xyz(p+r*d),xyz(d),-90,0)
        return cap.fuse(cyl(p,d,r,end,r)).clean()

    def contact_post(o,p,d,r,depth,details):
        # A removable threaded tip seats against a shoulder on the fixed post.
        h=float((p-o)@z)
        if h < 30.-1e-5 or not 1.5<=r<=7.:
            raise ValueError('insufficient contact stem clearance')
        radial=abs(d@z)<1e-5
        if radial:
            offset=float((o-p)@d)
            shift=details.get('dogleg_mm',0.)
            tangent=np.cross(z,d)
            if offset<25 or np.linalg.norm(p+offset*d+shift*tangent-o-h*z)>.005:
                raise ValueError('side axis not aligned with stand')
            rise=details.get('rise_mm',0.)
            upright=cyl(o,z,15,h+rise,8.)
            if 'collar_radius_mm' in details:
                upright=solid(upright.fuse(cyl(o,z,16,h-details['neck_mm'],details['collar_radius_mm'])))
            if shift:
                joint=p+offset*d
                elbow=cyl(joint+rise*z,np.sign(shift)*tangent,-5,abs(shift)+5,6.8 if rise else 7.)
                post=solid(upright.fuse(elbow))
                if rise:
                    post=solid(post.fuse(cyl(joint,np.sign(rise)*z,-4,abs(rise)+4,7.)))
                post=solid(post.fuse(cyl(p,d,14,offset+4,6.)))
            else:
                post=solid(upright.fuse(cyl(p,d,14,offset+6,6.)))
        elif depth is not None:
            mid=p-depth*z
            offset=o+h*z-p
            reach=float(np.linalg.norm(offset))
            if depth<36 or h-depth<32 or reach<29.99:raise ValueError('elbow clearance')
            # Avoid coincident cylindrical tangencies and partial end-face seams.
            cross=cyl(mid,offset/reach,-6,reach+6,7.5)
            post=solid(cyl(o,z,15,h-depth,8).fuse(cross).fuse(cyl(p,d,14,depth,8)))
        else:
            if np.linalg.norm(p-o-h*z)>.005 or d@z>-.99999:
                raise ValueError('support axis offset')
            # For short stations the register runs into the base block.
            post=cyl(p,d,14,h-14,8.)
        tip=rounded(p,d,r,13).fuse(cyl(p,d,13,14,4.5),cyl(p,d,14,23,2.675))
        return post,solid(tip),cyl(p,d,13.99,24,2.675)

    def clamp(p,d,h,extra,prefix,axis,r):
        # Study of a direct acting compact actuator on a cantilever.
        # Replace the provisional flange pattern with manufacturer geometry.
        lateral=abs(axis@z)<1.e-8
        length=float(np.linalg.norm(d))
        if lateral:
            if np.linalg.norm(d-(37-r)*axis)>.005:
                raise ValueError('ear support must be under the side flange')
            if h+r<46.:raise ValueError('side actuator too low')
        elif length<43. or h<30.:raise ValueError('insufficient clamp clearance')
        u=(ex if abs(axis@ex)<.5 else ey) if lateral else unit(d/length)
        v=np.cross(z,u)
        def b(*bounds):return box(p,u,v,z,*bounds)
        inclined=np.linalg.norm(axis-z)>1.e-8
        boss=b(-22.5,22.5,-22.5,22.5,30,44)
        if lateral:
            # The post stays vertical. Rotate the flange and its drill pattern
            # with the barrel, then join the post below the flange shoulder.
            def stem(*bounds):return box(p+d,u,v,z,*bounds)
            column=stem(-9,9,-10,10,15-h,r-22.5).fuse(stem(-9,9,-6,6,r-24,r-18))
            carrier=boss
        else:
            height=r+(37-r-axis@d)/(axis@z)
            column=b(length-9,length+9,-10,10,15-h,height)
            beam=b(0,length+(19 if inclined else 9),-10,10,30,44)
            carrier=beam.fuse(boss)
        carrier=solid(carrier.cut(cyl(p,z,29,45,8.2)))
        main=b(-22.5,22.5,-22.5,22.5,44,97)
        body=main.cut(cyl(p,z,43,56,8.15),cyl(p,z,50,91,16))
        for t in (52.5,88.5):
            body=body.cut(cyl(p+t*z,v,0,24,1.25))
        # Match-drilled flange with two location pins, two socket head screws.
        for j,(x,y) in enumerate(((-15.5,15.5),(15.5,-15.5))):
            a=p+x*u+y*v
            hole=cyl(a,z,29,55,4.)
            carrier=carrier.cut(hole);body=body.cut(hole)
            extra[prefix+'_FLANGE_PIN'+str(j+1)]=cyl(a,z,31,54,4.)
        for j,(x,y) in enumerate(((-15.5,-15.5),(15.5,15.5))):
            a=p+x*u+y*v
            carrier=carrier.cut(cyl(a,z,29,45,4.5))
            body=body.cut(cyl(a,z,43,56,3.594))
            extra[prefix+'_FLANGE_M8_'+str(j+1)]=bolt(a,30,44,55)
        extra[prefix+'_BARREL']=solid(body)
        if inclined:
            center=p+r*z
            rot=np.cross(z,axis)
            angle=math.degrees(math.acos(float(axis@z)))
            def turn(s):return s.rotate(xyz(center),xyz(center+rot),angle)
            carrier=turn(carrier)
            for key in extra:
                if key.startswith(prefix+'_FLANGE_') or key==prefix+'_BARREL':
                    extra[key]=turn(extra[key])
        return solid(column.fuse(carrier))

    def seat_interface(o,prefix,dx=0.,dy=0.,dz=0.):
        # Base dowels stay put. The keyed replaceable liners move with the
        # foot; their bores are offset back to the original pin axes.
        def block(*bounds):return box(o,ex,ey,z,*bounds)
        shift=dx*ex+dy*ey
        h=3.+dz
        frame=block(-21,21,-20,20,0,h).cut(block(-6,6,-6,6,-1,h+1))
        foot=block(dx-21,dx+21,dy-20,dy+20,h,h+13)
        pieces={};drills=[];holes=[]
        for name,key,shim,slot in [
            ('X',(-21,-17,-4,4),(-17,-14+dx,-4,4),(dx-22,dx-14,dy-4.4,dy+4.4)),
            ('Z' if side else 'Y',(-4,4,-20,-16),(-4,4,-16,-13+dy),(dx-4.4,dx+4.4,dy-21,dy-13))]:
            frame=frame.fuse(block(*key,h,h+4))
            foot=foot.cut(block(*slot,h-1,h+4.3))
            pieces[prefix+'_SHIM_'+name]=block(*shim,h,h+4)
        for i,(x,y) in enumerate(((-13,12),(13,-12),(-13,-12),(13,12))):
            a=o+x*ex+y*ey
            pin=i<2
            if pin:
                drills.append(cyl(a,z,-thickness-1,1,4))
                pieces[prefix+'_PIN'+str(i+1)]=cyl(a,z,-12,13,4)
                liner=cyl(a+shift,z,h,h+11,6).cut(block(x+dx+5.3,x+dx+7,y+dy-7,y+dy+7,h-1,h+12))
                foot=foot.cut(liner)
                pieces[prefix+'_BUSH'+str(i+1)]=solid(liner.cut(cyl(a,z,h-1,h+12,4)))
            else:
                drills.extend([cyl(a,z,-thickness-1,1,4.5),cyl(a,z,-thickness-1,-11,7)])
                pieces[prefix+'_M8_'+str(i-1)]=bolt(a+shift,-11,2.5,14)
                foot=foot.cut(cyl(a+shift,z,h-1,h+14,3.594))
            holes.append(dict(kind='D8' if pin else 'M8x1.25',axis_origin=xyz(a if pin else a+shift)))
            frame=frame.cut(cyl(a,z,-1,h+1,4. if pin else 4.5))
        pieces[prefix+'_SHIM_'+('Y' if side else 'Z')]=solid(frame)
        return foot,pieces,drills,holes

    def audit_interface():
        from itertools import product,combinations
        origin=np.zeros(3)
        results=[]
        for dx,dy,dz in product((-.2,0.,.2),repeat=3):
            foot,parts,drills,holes=seat_interface(origin,'TEST',dx,dy,dz)
            parts['FOOT']=solid(foot)
            parts['PLATE']=solid(box(origin,ex,ey,z,-24,24,-24,24,-thickness,0).cut(*drills))
            conflicts=[]
            connected={key:set() for key in parts}
            for (k,a),(l,b) in combinations(parts.items(),2):
                gap=a.distance(b)
                if gap>1.e-6:continue
                connected[k].add(l);connected[l].add(k)
                cut=a.intersect(b)
                if not cut.isValid():raise ValueError('invalid intersection')
                volume=sum(abs(s.Volume()) for s in cut.Solids())
                if volume>1.e-7:conflicts.append([k,l,volume])
            for i in ('1','2'):
                assert {'FOOT','TEST_PIN'+i}<=connected['TEST_BUSH'+i]
                assert {'PLATE','FOOT'}<=connected['TEST_M8_'+i]
            normal='TEST_SHIM_'+('Y' if side else 'Z')
            for k in parts:
                if '_SHIM_' in k and k!=normal:assert {normal,'FOOT'}<=connected[k]
            results.append(dict(local_mm=[dx,dy,dz],shim_mm=[3+dx,3+dy,3+dz],
                                screw_clearance_mm=.5-math.hypot(dx,dy),
                                pin_end_gap_mm=1+dz,clashes=conflicts))
        (out/(tag+'-adjustment.json')).write_text(json.dumps(dict(release=False,
            scope='Shared mounting interface only, matched replaceable spacers and two keyed bushings. Not full travel of attached hardware.',
            axes=[xyz(ex),xyz(ey),xyz(z)],tests=results),indent=2))
        assert len(results)==27 and not any(row['clashes'] for row in results)

    def mount(prefix,role,o,p,r,d,row):
        o=np.array(o,float);p=np.array(p,float);d=unit(d)
        if not np.isfinite([*o,*p,*d,r]).all():raise ValueError('nonfinite geometry')
        if abs(float(o@z)-face)>.01:raise ValueError('base does not meet datum')
        if any(abs((o-q)@ex)<43 and abs((o-q)@ey)<41 for q in bases):
            raise ValueError('overlaps prior 42x40 base')
        def block(*bounds):return box(o,ex,ey,z,*bounds)
        def land(q):
            missing=sum(abs(t.Volume()) for t in q.cut(table).Solids())
            if missing>.001:raise ValueError('plate void or edge at mount: %.4f mm3'%missing)
        # Check the old plate before any drilling, retaining the torch bay.
        land(block(-21,21,-20,20,-.25,0))
        foot,extra,drills,holes=seat_interface(o,prefix)
        for hole in holes:
            land(cyl(np.array(hole['axis_origin']),z,-thickness,0,5.5 if hole['kind']=='D8' else 8.))
        if role=='clamp':
            h=float((p-o)@z)
            ext=row.get('extension',0.)
            pole=p+r*(d-z)+ext*d
            tower=clamp(pole,o+((pole-o)@z)*z-pole,float((pole-o)@z),extra,prefix,d,r)
            stand=solid(foot.fuse(tower))
            tip=solid(rounded(p,d,r,16).fuse(cyl(p,d,16,55+ext,8),cyl(p,d,55+ext,62+ext,15.95)))
        else:
            tower,tip,bore=contact_post(o,p,d,r,row.get('elbow_depth_mm'),row)
            stand=solid(foot.fuse(tower).cut(bore))
        extra[prefix+'_STAND']=stand
        extra[prefix+'_PAD']=tip
        if set(extra)&set(all_parts):raise ValueError('duplicate component name')
        all_parts.update(extra)
        cuts.extend(drills);bases.append(o)
        row.update(installed=True,tip=xyz(p),radius_mm=r,direction=xyz(d),base=xyz(o),
                   fasteners=holes,central_opening_mm=[12,12,3],parts=sorted(extra))

    for st in [*report['stations'],*report.get('ears',[])]:
        k='F'+str(st['owner'])
        def add(prefix,role,origin,point,r,d,depth=None,details=None):
            row=dict(owner=int(st['owner']),prefix=prefix,role=role,installed=False,elbow_depth_mm=depth)
            if details:row.update({f:details[f] for f in ('dogleg_mm','collar_radius_mm','neck_mm','extension','rise_mm') if f in details})
            rows.append(row)
            try:mount(prefix,role,origin,point,float(r),d,row)
            except Exception as e:row['reason']=str(e)[:180]
        o=np.array(st['base'],float)
        if 'point' in st and 'radius_mm' in st:
            axis=unit(st['axis'])
            add(k+'_EARBACK','side',o,st['support'],st['radius_mm'],-axis)
            add(k+'_EARCLAMP','clamp',st['arm_base'],st['point'],st['radius_mm'],axis,details=st)
            for j,rest in enumerate(st['rests']):
                add(k+'_REST'+str(j),'support',rest['base'],rest['point'],rest['radius_mm'],-z,rest.get('elbow_depth_mm'))
            for j,l in enumerate(st['locators']):
                add(k+'_SIDE'+str(j),'side',l['base'],l['point'],l['radius_mm'],l['outward'],details=l)
            continue
        add(k+'_SUPPORT','support',o,st['support'],st['pad_radius_mm'],-z)
        for j,rest in enumerate(st.get('rests',[])):
            add(k+'_REST'+str(j),'support',rest['base'],rest['point'],rest['radius_mm'],-z,rest.get('elbow_depth_mm'))
        if st.get('arm_direction') is not None:
            a=unit(st['arm_direction'])
            add(k+'_CLAMP','clamp',st['arm_base'],st['clamp'],st['pad_radius_mm'],st.get('clamp_axis',z))
        else:
            rows.append(dict(owner=int(st['owner']),prefix=k+'_CLAMP',role='clamp',
                             installed=False,reason='no arm direction'))
        for i,l in enumerate(st.get('locators',[])):
            point=np.array(l['point'],float);d=unit(l['outward'])
            base=point+d*l.get('offset_mm',40.)
            base-=z*(base@z-face)
            add(k+'_SIDE'+str(i),'side',l.get('base',base),point,l['radius_mm'],d,details=l)
    if cuts:
        study['table']=solid(table.cut(*cuts))
    result=dict(release=False,tag=tag,rows=rows,pad_gap_mm=0.,mounts=len(bases),
                parts=len(all_parts),stroke_mm=20.,base_normal=xyz(z),
                limits=['Nominal tangent contacts require contact and motion checks.',
                        'Flange, piston and ports are layout geometry, not certified AirTAC parts.',
                        'D9 plate clearance with D14 counterbore. M8 pitch cylinders in stands.',
                        'Keyed eccentric bushes and replacement spacers. Full assembly adjustment travel, loads, pressure loss, loading, seals and thread strength unverified.'])
    (out/(tag+'-build43.json')).write_text(json.dumps(result,indent=2,allow_nan=False))
    audit_interface()
    return all_parts
