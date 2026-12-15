"""Write a Bambu Studio project with one part per plate: vr_stand.3mf.

Plates: 1 thread test ring (print first, screw it onto the Droid post), 2 cradle, 3 base.
Run cradle.py and base.py first (they write the STLs). Copied from parametric/marker-holder. Layout follows a project saved
by Bambu Studio 02.08 (print/face-cam-boom/bambu/m5_nuts.3mf): objects in
3D/Objects/, plate membership in Metadata/model_settings.config.

No project_settings.config is written on purpose: Bambu Studio keeps whatever
printer, filament and process presets are selected when the file is opened.
"""
import uuid
import zipfile
from pathlib import Path

import trimesh

HERE = Path(__file__).parent
OUT = HERE / "vr_stand.3mf"
BED = 256.0                      # P1S plate, mm
PLATE_STRIDE = BED * (1 + 1 / 5) # Bambu puts plate 2 one plate + 20% gap to the right
APP = "BambuStudio-02.08.04.57"
NS = ('xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" '
      'xmlns:BambuStudio="http://schemas.bambulab.com/package/2021" '
      'xmlns:p="http://schemas.microsoft.com/3dmanufacturing/production/2015/06" '
      'requiredextensions="p"')
PARTS = [("vr_stand_thread_test", "1 Thread test ring"), ("vr_stand_cradle", "2 Cradle"),
         ("vr_stand_base", "3 Base")]
TEST_H = 8.0                     # mm of the cradle hub kept for the thread test ring


def thread_test():
    import manifold3d as mf
    c = trimesh.load(HERE / "vr_stand_cradle.stl")
    m = mf.Manifold(mf.Mesh(c.vertices.astype("float32"), c.faces.astype("uint32")))
    g = (m ^ mf.Manifold.cube((300, 300, TEST_H)).translate((-150, -150, c.bounds[0][2]))).to_mesh()
    return trimesh.Trimesh(g.vert_properties[:, :3], g.tri_verts)


def uid():
    return str(uuid.uuid4())


def mesh_xml(mesh_id, mesh):
    v = "\n".join(f'     <vertex x="{x:.6f}" y="{y:.6f}" z="{z:.6f}"/>' for x, y, z in mesh.vertices)
    t = "\n".join(f'     <triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in mesh.faces)
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<model unit="millimeter" xml:lang="en-US" {NS}>
 <metadata name="BambuStudio:3mfVersion">1</metadata>
 <resources>
  <object id="{mesh_id}" p:UUID="{uid()}" type="model">
   <mesh>
    <vertices>
{v}
    </vertices>
    <triangles>
{t}
    </triangles>
   </mesh>
  </object>
 </resources>
 <build/>
</model>
'''


def main():
    files, objects, items, rels, settings, plates = {}, [], [], [], [], []
    for i, (key, label) in enumerate(PARTS):
        mesh = thread_test() if key == "vr_stand_thread_test" else trimesh.load(HERE / f"{key}.stl")
        lo, hi = mesh.bounds
        mesh.apply_translation((-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]))
        assert mesh.is_watertight, key
        assert max(mesh.extents[:2]) < BED, f"{key} does not fit the plate"
        mesh_id, obj_id, path = 2 * i + 1, 2 * i + 2, f"3D/Objects/object_{i + 1}.model"
        files[path] = mesh_xml(mesh_id, mesh)
        rels.append(f' <Relationship Target="/{path}" Id="rel-{i + 1}" '
                    'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>')
        objects.append(f'''  <object id="{obj_id}" p:UUID="{uid()}" type="model">
   <components>
    <component p:path="/{path}" objectid="{mesh_id}" p:UUID="{uid()}" transform="1 0 0 0 1 0 0 0 1 0 0 0"/>
   </components>
  </object>''')
        cx, cy = i * PLATE_STRIDE + BED / 2, BED / 2
        items.append(f'  <item objectid="{obj_id}" p:UUID="{uid()}" '
                     f'transform="1 0 0 0 1 0 0 0 1 {cx:g} {cy:g} 0" printable="1"/>')
        settings.append(f'''  <object id="{obj_id}">
    <metadata key="name" value="{label}"/>
    <metadata key="extruder" value="1"/>
    <part id="1" subtype="normal_part">
      <metadata key="name" value="{label}"/>
      <metadata key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"/>
    </part>
  </object>''')
        plates.append(f'''  <plate>
    <metadata key="plater_id" value="{i + 1}"/>
    <metadata key="plater_name" value="{label}"/>
    <metadata key="locked" value="false"/>
    <model_instance>
      <metadata key="object_id" value="{obj_id}"/>
      <metadata key="instance_id" value="0"/>
      <metadata key="identify_id" value="{100 + i}"/>
    </model_instance>
  </plate>''')
        print(f"plate {i + 1}: {label}, {mesh.extents[0]:.1f} x {mesh.extents[1]:.1f} x {mesh.extents[2]:.1f} mm")

    nl = "\n"
    files["3D/3dmodel.model"] = f'''<?xml version="1.0" encoding="UTF-8"?>
<model unit="millimeter" xml:lang="en-US" {NS}>
 <metadata name="Application">{APP}</metadata>
 <metadata name="BambuStudio:3mfVersion">1</metadata>
 <metadata name="Title">VR stand</metadata>
 <resources>
{nl.join(objects)}
 </resources>
 <build p:UUID="{uid()}">
{nl.join(items)}
 </build>
</model>
'''
    files["3D/_rels/3dmodel.model.rels"] = f'''<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
{nl.join(rels)}
</Relationships>
'''
    files["Metadata/model_settings.config"] = f'''<?xml version="1.0" encoding="UTF-8"?>
<config>
{nl.join(settings)}
{nl.join(plates)}
  <assemble>
  </assemble>
</config>
'''
    files["_rels/.rels"] = '''<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
 <Relationship Target="/3D/3dmodel.model" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>
</Relationships>
'''
    files["[Content_Types].xml"] = '''<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
 <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
 <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>
 <Default Extension="png" ContentType="image/png"/>
 <Default Extension="gcode" ContentType="text/x.gcode"/>
</Types>
'''
    order = ["[Content_Types].xml", "_rels/.rels", "3D/3dmodel.model", "3D/_rels/3dmodel.model.rels"]
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for name in order + sorted(n for n in files if n not in order):
            z.writestr(name, files[name])
    print(f"-> {OUT.name}")


if __name__ == "__main__":
    main()
