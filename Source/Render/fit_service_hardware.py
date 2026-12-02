"""Mount the front service sockets and plumb both valves on the v0.3.11 GLB."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

import numpy as np

from move_landing_gear import read_glb


SOURCE_SHA256 = "a1ebfb80ad25e2a6e2421f8cc34f7e92df100fbf0efe74137e2c4ad9d0fef9f8"
PORTS = {"FuelOutlet": (-.430, "08"), "FuelInlet": (.650, "12")}
DTYPES = {5123: "<u2", 5125: "<u4", 5126: "<f4"}
WIDTHS = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


def unit(vector):
    return vector / np.linalg.norm(vector)


class FixedMesh:
    def __init__(self, document, binary, primitive):
        self.doc, self.binary, self.primitive = document, binary, primitive
        self.mesh = {name: self.values(idx) for name, idx in primitive["attributes"].items()}
        self.triangles = self.values(primitive["indices"]).reshape(-1, 3)
        self.faces = []

    def values(self, index):
        a = self.doc["accessors"][index]
        v = self.doc["bufferViews"][a["bufferView"]]
        assert v.get("buffer", 0) == 0 and "byteStride" not in v
        dtype = np.dtype(DTYPES[a["componentType"]])
        length, width = a["count"], WIDTHS[a["type"]]
        return np.frombuffer(self.binary, dtype, count=length*width,
            offset=v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(length, width).copy()

    def select(self, low, high):
        positions = self.mesh["POSITION"]
        mask = np.all((positions >= np.array(low) - .00005) &
                      (positions <= np.array(high) + .00005), axis=1)
        selected = mask[self.triangles]
        if not selected.any() or (selected.any(1) != selected.all(1)).any():
            raise ValueError(f"Selection splits a part or misses it at {low}")
        return mask

    def shift(self, low, high, offset):
        self.mesh["POSITION"][self.select(low, high)] += offset

    def remove(self, low, high):
        mask = self.select(low, high)
        self.triangles = self.triangles[~mask[self.triangles].all(1)]

    def face(self, *points):
        face = np.asarray(points, dtype=float)
        normal = unit(np.cross(face[1]-face[0], face[2]-face[0]))
        self.faces.append((face, np.tile(normal, (len(points),1))))

    def box(self, low, high):
        x, y, z = low
        a, b, c = high
        points = [(x,y,z),(x,y,c),(x,b,c),(x,b,z),(a,y,z),(a,y,c),(a,b,c),(a,b,z)]
        for face in [(0,1,2,3),(4,7,6,5),(1,5,6,2),(0,3,7,4),(3,2,6,7),(0,4,5,1)]:
            self.face(*(points[i] for i in face))

    def sweep(self, points, radius, sides=24, smooth=True):
        points = np.asarray(points, float)
        lengths = np.diff(points, axis=0)
        tangents = lengths / np.linalg.norm(lengths,axis=1)[:,None]
        tangents = [tangents[0], *(unit(a+b) for a,b in zip(tangents, tangents[1:])), tangents[-1]]
        guide = np.eye(3)[np.argmin(np.max(np.abs(tangents),axis=0))]
        phases = 2*np.pi*np.arange(sides)/sides
        directions = []
        for tangent in tangents:
            side = unit(np.cross(guide, tangent))
            up = np.cross(tangent, side)
            directions.append(np.cos(phases)[:,None]*side + np.sin(phases)[:,None]*up)
        rings = points[:,None,:] + radius*np.array(directions)
        for i in range(len(points)-1):
            for j in range(sides):
                k=(j+1)%sides
                quad = [rings[i,j], rings[i,k], rings[i+1,k], rings[i+1,j]]
                if smooth:
                    self.faces.append((quad, [directions[i][j], directions[i][k], directions[i+1][k], directions[i+1][j]]))
                else:
                    self.face(*quad)
        for j in range(1,sides-1):
            self.face(rings[0,0],rings[0,j+1],rings[0,j])
            self.face(rings[-1,0],rings[-1,j],rings[-1,j+1])

    def finish(self, views):
        attrs=self.primitive["attributes"]
        # Remove all discarded vertices, including points from the original open-ended branches.
        indices, old=np.unique(self.triangles, return_inverse=True)
        triangles=old.reshape(-1,3)
        mesh={name:data[indices] for name,data in self.mesh.items()}
        if self.faces:
            positions=[]; normals=[]; add_indices=[]; start=len(indices)
            for pts, ns in self.faces:
                positions.extend(pts); normals.extend(ns)
                add_indices.extend((start,start+j,start+j+1) for j in range(1,len(pts)-1))
                start+=len(pts)
            n=len(positions)
            extra={"POSITION":positions,"NORMAL":normals,"TEXCOORD_0":np.zeros((n,2)),
                   "COLOR_0":np.tile(mesh["COLOR_0"][0],(n,1))}
            for name,values in extra.items():
                mesh[name]=np.concatenate([mesh[name],np.array(values,dtype=mesh[name].dtype)])
            triangles=np.concatenate([triangles,add_indices])
        def replace(idx, data):
            a=self.doc["accessors"][idx]
            data=np.asarray(data, dtype=DTYPES[a["componentType"]])
            view=a["bufferView"]
            assert a.get("byteOffset",0)==0 and "byteStride" not in self.doc["bufferViews"][view]
            views[view]=data.tobytes()
            a["count"]=len(data)
            if "min" in a:
                a["min"],a["max"]=data.min(axis=0).tolist(),data.max(axis=0).tolist()
        for name,idx in attrs.items():
            replace(idx,mesh[name])
        assert triangles.max()<65535
        replace(self.primitive["indices"],triangles.reshape(-1,1))


def ray_hit(origin, direction, triangles):
    e1, e2 = triangles[:,1]-triangles[:,0],triangles[:,2]-triangles[:,0]
    p = np.cross(direction,e2)
    det=np.einsum('ij,ij->i',e1,p)
    good=abs(det)>1.e-8
    inv=np.divide(1.,det,out=np.zeros_like(det),where=good)
    off=origin-triangles[:,0]
    u=inv*np.einsum('ij,ij->i',off,p)
    q=np.cross(off,e1)
    v=inv*(q@direction)
    dist=inv*np.einsum('ij,ij->i',e2,q)
    hits=np.flatnonzero(good&(u>=0)&(v>=0)&(u+v<=1)&(dist>0))
    if not len(hits):
        raise ValueError("The manifold must meet the actual tank shell")
    i=hits[np.argmin(dist[hits])]
    normal=unit(np.cross(e1[i],e2[i]))
    if np.dot(normal,direction)>0:
        normal=-normal
    return origin+direction*dist[i],normal


def install_pipe(m, z, tank):
    alloy,steel,rubber=m["02"],m["03"],m["14"]
    # The old single branch ended short at both ends. The new one runs
    # through the bulkhead to the valve flange and seats in the tank wall.
    alloy.remove((-1.020,1.288,z-.052),(-.5534,1.7834,z+.052))
    points=[(-1.108,1.250,z),(-.925,1.250,z)]
    for t in np.linspace(0,np.pi/2,11)[1:]:
        points.append((-.925+.120*np.sin(t),1.370-.120*np.cos(t),z))
    points.append((-.805,1.605,z))
    bend=np.deg2rad(25)
    for t in np.linspace(0,bend,5)[1:]:
        points.append((-.805+.18*(1-np.cos(t)),1.605+.18*np.sin(t),z))
    axis=np.array([np.sin(bend),np.cos(bend),0.])
    hit,normal=ray_hit(np.array(points[-1]),axis,tank)
    points.append(hit+.026*axis)
    alloy.sweep(points,.048)
    # A pad normal to the shell dips into it. The flange and gasket overlap
    # the tube and pad along their actual surface normal.
    steel.sweep((hit-.020*normal,hit+.017*normal),.088)
    rubber.sweep((hit+.014*normal,hit+.026*normal),.071)
    steel.sweep((hit+.024*normal,hit+.042*normal),.078)
    along_z=unit(np.cross(normal,[1,0,0]))
    cross=unit(np.cross(normal,along_z))
    for t in np.arange(6)*np.pi/3:
        bolt=hit+.061*(np.cos(t)*along_z+np.sin(t)*cross)
        steel.sweep((bolt+.040*normal,bolt+.049*normal),.008,6,False)
    # A gland spans the backplate, closing the old gap at the valve.
    steel.sweep(((-1.086,1.250,z),(-1.010,1.250,z)),.070)
    rubber.sweep(((-1.069,1.250,z),(-1.057,1.250,z)),.079)
    return hit


def service_cabinet(m,tank,nodes):
    for node,(z,color) in PORTS.items():
        for key,low,high in [
            (color,(-1.341,1.285,z-.055),(-1.334,1.395,z+.055)),
            (color,(-1.211,1.409,z-.086),(-1.159,1.461,z+.086)),
            ("14",(-1.334,1.260,z-.080),(-1.253,1.420,z+.080)),
            ("10",(-1.210,1.350,z-.025),(-1.160,1.435,z+.025)),
            ("02",(-1.260,1.267,z-.073),(-1.110,1.413,z+.073)),
            ("03",(-1.118,1.240,z-.100),(-1.065,1.440,z+.100)),
        ]:
            m[key].shift(low,high,(0,-.090,0))
        nodes[node]["translation"]=[-1.341,1.250,z]
        install_pipe(m,z,tank)
        width=.177 if node=="FuelOutlet" else .107
        m["01"].box((-1.335,1.055,z-width),(-1.316,1.130,z+width))
        m["15"].shift((-1.037,1.172,z-.16),(-1.035,1.218,z+.16),(-.300,-.103,0))
        for side in (-1,1):
            uz=z+side*(width-.022)
            m["03"].box((-1.324,.997,uz-.010),(-1.247,1.009,uz+.010))
            m["03"].box((-1.326,.999,uz-.010),(-1.315,1.085,uz+.010))
    m["01"].box((-1.270,1.272,-.339),(-1.247,1.393,.519))
    m["15"].shift((-1.037,1.308,-.283),(-1.035,1.394,.463),(-.235,-.022,0))
    for z in (-.311,.491):
        m["03"].sweep(((-1.253,1.334,z),(-1.026,1.334,z)),.016)
        m["03"].sweep(((-1.275,1.334,z),(-1.268,1.334,z)),.009,6,False)


def mount_front_sockets(m):
    dark,steel=m["04"],m["03"]
    # Feet sit on the transverse frame at z 4.790, with two uprights and
    # triangular braces carrying the existing three front sockets and loom.
    for x in (-.315,.315):
        dark.box((x-.044,1.434,4.505),(x+.044,1.463,4.845))
        dark.box((x-.027,1.448,4.536),(x+.027,1.735,4.589))
        steel.sweep(((x,1.456,4.794),(x,1.682,4.566)),.022)
        steel.sweep(((x,1.46,4.807),(x,1.475,4.807)),.016,6,False)
    dark.box((-.353,1.601,4.548),(.353,1.766,4.577))
    for x in (-.23,0,.23):
        steel.sweep(((x,1.680,4.573),(x,1.680,4.598)),.059)
        for side in (-1,1):
            steel.sweep(((x+side*.043,1.739,4.573),(x+side*.043,1.739,4.585)),.008,6,False)
    for x in (-.110,.110):
        m["03"].sweep(((x-.008,1.720,4.550),(x+.008,1.720,4.550)),.046)


def build(source, output):
    raw=source.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=SOURCE_SHA256:
        raise ValueError("Expected the Ready-Set-Gas Semi v0.3.11 model with its landing gear moved aft")
    d,b=read_glb(raw)
    nodes={n["name"]:n for n in d["nodes"]}
    body=d["meshes"][nodes["Fuel_Trailer_Body"]["mesh"]]["primitives"]
    parts={d["materials"][p["material"]]["name"][:2]:FixedMesh(d,b,p) for p in body}
    shell=parts["01"]; tank=shell.mesh["POSITION"][shell.triangles]
    service_cabinet(parts,tank,nodes)
    mount_front_sockets(parts)
    nodes["ReadySetGas"]["extras"]["TankerRigRevision"]="0.3.12"
    changed={}
    for k in ("01","02","03","04","08","10","12","14","15"):
        parts[k].finish(changed)
    packed=bytearray()
    for i,view in enumerate(d["bufferViews"]):
        old=view.get("byteOffset",0)
        chunk=changed.get(i,b[old:old+view["byteLength"]])
        packed.extend(bytes(-len(packed)%4))
        view["byteOffset"],view["byteLength"]=len(packed),len(chunk)
        packed.extend(chunk)
    packed.extend(bytes(-len(packed)%4))
    d["buffers"][0]["byteLength"]=len(packed)
    text=json.dumps(d,ensure_ascii=True,separators=(",",":")).encode()
    text+=b" "*(-len(text)%4)
    output.write_bytes(struct.pack("<4sIII4s",b"glTF",2,28+len(text)+len(packed),len(text),b"JSON")
                       +text+struct.pack("<I4s",len(packed),b"BIN\0")+packed)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path)
    p.add_argument("output",type=Path)
    args=p.parse_args()
    build(args.source,args.output)
