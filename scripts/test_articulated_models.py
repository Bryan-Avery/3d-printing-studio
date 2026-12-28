import json
from pathlib import Path
import tempfile
import unittest
from build_blender_models import validate_motion, check_connected
from test_build_blender_models import write_stl


class ArticulatedValidationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.directory=Path(self.tmp.name)
        self.manifest={"motion_report":"joint-checks.json","joint_count":1,
                       "joint_sweep_degrees":8, "expected_surface_components":5,
                       "target_length_mm":140}
        def samples(angles,key):
            return [{key:a,"triangle_intersections":0} for a in angles]
        self.data={"status":"passed","joint_count":1,
            "body_joints":[{"joint":1,"radial_clearance_mm":.6,
                            "axial_clearance_mm":.8,"retention_margin_mm":.9,
                            "simulated_positions":samples([-8,-4,0,4,8],"angle_deg")}],
            "whole_chain_poses":samples([-8,0,8],"angle_per_joint_deg"),
            "removable_pivot_checks":[{"part":p,"simulated_positions":samples([-15,-8,0,8,15],"angle_deg")}
                                      for p in ("head","wing-left","wing-right")],
            "print_layout_intersections":0,
            "print_layout_base_z_mm":{p:0 for p in ("body-1","body-2","head","wing-left","wing-right")},
            "plug_clearance_mm":.45,"assembled_dimensions_mm":[95,140,74]}
    def check(self):
        (self.directory/"joint-checks.json").write_text(json.dumps(self.data))
        return validate_motion(self.directory,self.manifest)
    def test_motion_pass(self):
        self.assertEqual(self.check()["joint_count"],1)
    def test_motion_collision(self):
        self.data["body_joints"][0]["simulated_positions"][2]["triangle_intersections"]=1
        with self.assertRaises(ValueError):self.check()
    def test_missing_angle(self):
        self.data["whole_chain_poses"].pop()
        with self.assertRaises(ValueError):self.check()
    def test_pin_retention(self):
        self.data["body_joints"][0]["retention_margin_mm"]=.2
        with self.assertRaises(ValueError):self.check()
    def test_print_layout_overlap(self):
        self.data["print_layout_intersections"]=1
        with self.assertRaises(ValueError):self.check()
    def test_print_layout_floating_piece(self):
        self.data["print_layout_base_z_mm"]["head"]=.5
        with self.assertRaises(ValueError):self.check()
    def test_expected_components(self):
        a,b=self.directory/"a.stl",self.directory/"b.stl"
        write_stl(a,[(0,0,0),(1,0,0),(0,1,0)])
        write_stl(b,[(10,0,0),(11,0,0),(10,1,0)])
        self.assertEqual(check_connected([a,b],2)["surface_components"],2)
        with self.assertRaises(ValueError):check_connected([a,b],1)
