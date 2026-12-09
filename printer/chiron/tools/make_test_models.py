import sys, os
out = sys.argv[1]
def box(x0,y0,z0,x1,y1,z1):
    v=[(x0,y0,z0),(x1,y0,z0),(x1,y1,z0),(x0,y1,z0),(x0,y0,z1),(x1,y0,z1),(x1,y1,z1),(x0,y1,z1)]
    f=[(0,2,1),(0,3,2),(4,5,6),(4,6,7),(0,1,5),(0,5,4),(1,2,6),(1,6,5),(2,3,7),(2,7,6),(3,0,4),(3,4,7)]
    return [(v[a],v[b],v[c]) for a,b,c in f]
def write(name, tris):
    with open(os.path.join(out,name),"w") as fh:
        fh.write("solid m\n")
        for t in tris:
            fh.write(" facet normal 0 0 0\n  outer loop\n")
            for p in t: fh.write("   vertex %.3f %.3f %.3f\n"%p)
            fh.write("  endloop\n endfacet\n")
        fh.write("endsolid m\n")
write("cal-cube-20mm.stl", box(-10,-10,0,10,10,20))
t=[]
for cx,cy in [(-150,-150),(150,-150),(0,0),(-150,150),(150,150)]:
    t+=box(cx-20,cy-20,0,cx+20,cy+20,0.4)
write("first-layer-test-5-squares.stl", t)
