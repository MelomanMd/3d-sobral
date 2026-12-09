"""Fast, dependency-free regression tests; no Blender or asset writes in public/."""
import argparse
import copy
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import glb
import pipeline


def write_glb(path, doc, binary=b''):
    text = json.dumps(doc).encode()
    text += b' ' * (-len(text) % 4)
    binary += b'\x00' * (-len(binary) % 4)
    chunks = struct.pack('<II', len(text), 0x4E4F534A) + text
    if binary:
        chunks += struct.pack('<II', len(binary), 0x004E4942) + binary
    path.write_bytes(struct.pack('<4sII', b'glTF', 2, 12 + len(chunks)) + chunks)


def fixture():
    return {'asset': {'version': '2.0'}, 'nodes': [{'name': 'Root', 'children': [1]}, {'name': 'Garment', 'mesh': 0}],
            'meshes': [{'primitives': [{'attributes': {'POSITION': 0, 'NORMAL': 1, 'TEXCOORD_0': 2, 'TEXCOORD_1': 2}, 'indices': 3, 'material': 0}]}],
            'accessors': [{'count': 3}, {'count': 3}, {'count': 3}, {'count': 3}],
            'materials': [{'name': 'fabric_primary', 'extras': {'sobralRole': 'fabric_primary'}}]}


class SourceBudgetTests(unittest.TestCase):
    def test_welding_does_not_reduce_the_source_relative_budget(self):
        self.assertAlmostEqual(glb.source_budget_ratio(10000, 8000, 0.05), 502 / 8000)
        self.assertGreater(glb.source_budget_ratio(10000, 8000, 0.05), 0.05)

    def test_integer_floor_and_closed_mesh_step_are_guarded(self):
        self.assertAlmostEqual(glb.source_budget_ratio(1966, 1900, 0.05), 101 / 1900)
        self.assertEqual(glb.source_budget_ratio(100, 100, 1), 1)
        with self.assertRaises(ValueError):
            glb.source_budget_ratio(10000, 400, 0.05)

    def test_achieved_budgets_are_checked_not_just_requested_ratios(self):
        mesh = {'node': 'test', 'source_triangles': 10000, 'requested_ratio': 0.05, 'triangles': 502}
        pipeline.check_triangle_budgets({'meshes': [mesh]})
        for actual in [499, 503, 1200]:
            with self.assertRaises(RuntimeError):
                pipeline.check_triangle_budgets({'meshes': [{**mesh, 'triangles': actual}]})

    def test_invalid_budgets_are_rejected(self):
        for counts in [(0, 1, 0.05), (1, 0, 0.05), (1, 1, 0), (1, 1, 1.1)]:
            with self.assertRaises(ValueError):
                glb.source_budget_ratio(*counts)


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'model.glb'

    def test_inventory_counts_and_hash(self):
        write_glb(self.path, fixture())
        info = glb.inventory(self.path)
        self.assertEqual(info['triangles'], 1)
        self.assertEqual(info['vertices'], 3)
        self.assertEqual(info['sha256'], glb.sha256(self.path))
        glb.preflight(self.path)

    def test_nonindexed_counts(self):
        doc = fixture()
        del doc['meshes'][0]['primitives'][0]['indices']
        write_glb(self.path, doc)
        self.assertEqual(glb.inventory(self.path)['triangles'], 1)

    def test_rejects_deforming_or_unsupported_sources(self):
        for key, value in [('animations', [{}]), ('skins', [{}]), ('extensionsRequired', ['UNKNOWN'])]:
            doc = fixture(); doc[key] = value
            write_glb(self.path, doc)
            with self.assertRaises(ValueError): glb.preflight(self.path)
        doc = fixture(); doc['meshes'][0]['primitives'][0]['targets'] = [{}]
        write_glb(self.path, doc)
        with self.assertRaises(ValueError): glb.preflight(self.path)

    def test_rejects_duplicate_names(self):
        doc = fixture(); doc['nodes'][1]['name'] = 'Root'
        write_glb(self.path, doc)
        with self.assertRaises(ValueError): glb.preflight(self.path)

    def test_rejects_instanced_meshes(self):
        doc = fixture(); doc['nodes'].append({'name': 'Instance', 'mesh': 0})
        write_glb(self.path, doc)
        with self.assertRaises(ValueError): glb.preflight(self.path)

    def test_rejects_truncated_container(self):
        write_glb(self.path, fixture())
        self.path.write_bytes(self.path.read_bytes()[:-1])
        with self.assertRaises(ValueError): glb.read_glb(self.path)

    def test_preserves_hierarchy_roles_uvs_and_transforms(self):
        source = self.path.with_name('source.glb')
        original = fixture(); write_glb(source, original)
        write_glb(self.path, original); glb.assert_preserved(source, self.path)
        mutations = []
        doc = copy.deepcopy(original); doc['nodes'][0]['children'] = []; mutations.append(doc)
        doc = copy.deepcopy(original); doc['nodes'][1]['translation'] = [1, 0, 0]; mutations.append(doc)
        doc = copy.deepcopy(original); doc['materials'][0]['extras']['sobralRole'] = 'neutral'; mutations.append(doc)
        doc = copy.deepcopy(original); del doc['meshes'][0]['primitives'][0]['attributes']['TEXCOORD_1']; mutations.append(doc)
        doc = copy.deepcopy(original); doc['meshes'][0]['primitives'].append(copy.deepcopy(doc['meshes'][0]['primitives'][0])); mutations.append(doc)
        for doc in mutations:
            write_glb(self.path, doc)
            with self.assertRaises(ValueError): glb.assert_preserved(source, self.path)
        self.assertEqual(glb.local_matrix({'translation': [1, 2, 3]})[-4:], [1, 2, 3, 1])

    def test_texture_dimensions_and_gpu_estimate(self):
        png = b'\x89PNG\r\n\x1a\n' + b'\x00' * 8 + struct.pack('>II', 4, 2)
        self.assertEqual(glb.image_size(png), (4, 2))
        self.assertEqual(glb.texture_info(png)['estimated_rgba8_mip_bytes'], (8 + 2 + 1) * 4)
        jpeg = b'\xff\xd8\xff\xc0' + struct.pack('>H B H H', 8, 8, 128, 256) + b'\x00'
        self.assertEqual(glb.image_size(jpeg), (256, 128))
        webp = b'RIFF' + b'\x00' * 4 + b'WEBPVP8X' + b'\x00' * 8 + (31).to_bytes(3, 'little') + (15).to_bytes(3, 'little')
        self.assertEqual(glb.image_size(webp), (32, 16))

    def test_localized_tangent_repair(self):
        doc = fixture()
        doc['accessors'] = [
            {'count': 1}, {'count': 1, 'componentType': 5126, 'bufferView': 0}, {'count': 1}, {'count': 3},
            {'count': 1, 'componentType': 5126, 'bufferView': 1}]
        doc['bufferViews'] = [{'byteOffset': 0, 'byteLength': 12}, {'byteOffset': 12, 'byteLength': 16}]
        doc['meshes'][0]['primitives'][0]['attributes']['TANGENT'] = 4
        write_glb(self.path, doc, struct.pack('<7f', 0, 0, 1, 0, 0, 0, 0))
        self.assertEqual(glb.repair_zero_tangents(self.path), 1)
        self.assertEqual(glb.repair_zero_tangents(self.path), 0)
        _, data = glb.read_glb(self.path)
        tangent = struct.unpack_from('<4f', data, 12)
        self.assertAlmostEqual(sum(x*x for x in tangent[:3]), 1)
        self.assertEqual(tangent[3], 1)


class PipelineTests(unittest.TestCase):
    def test_ratio_validation(self):
        self.assertEqual(pipeline.ratios_arg('0.5,0.025'), [0.5, 0.025])
        for value in ['0', '-1', '2', 'nan', 'inf', '0.5,0.5', 'oops']:
            with self.assertRaises(argparse.ArgumentTypeError): pipeline.ratios_arg(value)

    def test_source_paths_cannot_escape_repo(self):
        with self.assertRaises(ValueError): pipeline.source_path('../not-a-repo-input.glb')

    def test_all_five_desktop_mobile_profiles(self):
        args = SimpleNamespace(manifest=HERE/'models.json', all=True, models=None, variants='both', ratios=[0.5], normal_size=None, map_size=None)
        jobs = pipeline.plan(args)
        self.assertEqual(len(jobs), 10)
        self.assertEqual(len({j['id'] for j in jobs}), 10)
        self.assertTrue(all(j['config']['source_kind'] == 'runtime_baseline' for j in jobs))
        self.assertTrue(all(len(j['maps']) == (0 if j['name'] == 'strassenbau' else 4) for j in jobs))
        street = [j for j in jobs if j['name'] == 'strassenbau']
        self.assertEqual(street[0]['source'], street[1]['source'])
        self.assertTrue(street[0]['source'].endswith('strassenbau-regions-v3-clean-hands.glb'))

    def test_unknown_profile_rejected(self):
        args = SimpleNamespace(manifest=HERE/'models.json', all=False, models=['missing'], variants='desktop', ratios=[0.5], normal_size=None, map_size=None)
        with self.assertRaises(ValueError): pipeline.plan(args)

    def test_stage_resume_checks_artifact_hash(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); artifact = root/'output.txt'; calls = []
            def action():
                calls.append(1); artifact.write_text('expected')
            pipeline.stage(root, 'test', action, [artifact], False)
            pipeline.stage(root, 'test', action, [artifact], True)
            self.assertEqual(calls, [1])
            artifact.write_text('tampered')
            with self.assertRaises(RuntimeError): pipeline.stage(root, 'test', action, [artifact], True)

    def test_validator_errors_fail_even_when_cli_exits_zero(self):
        with tempfile.TemporaryDirectory() as temp:
            log = Path(temp)/'validation.csv'
            def fake_command(argv, output):
                Path(output).write_text('code,message,severity,pointer\nBROKEN,Invalid geometry,0,/meshes/0\n')
            with patch.object(pipeline, 'command', fake_command):
                with self.assertRaises(RuntimeError): pipeline.validate_asset('unused', 'unused.glb', log)
            def clean_command(argv, output):
                Path(output).write_text('code,message,severity,pointer\nUNUSED_OBJECT,Unused,2,/bufferViews/0\n')
            with patch.object(pipeline, 'command', clean_command): pipeline.validate_asset('unused', 'unused.glb', log)

    def test_source_hash_change_detected(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp)/'source'; source.write_text('original')
            job = {'source': str(source), 'source_sha256': glb.sha256(source), 'maps': {}, 'map_hashes': {}}
            pipeline.verify_inputs(job)
            source.write_text('changed')
            with self.assertRaises(RuntimeError): pipeline.verify_inputs(job)


if __name__ == '__main__':
    unittest.main()
