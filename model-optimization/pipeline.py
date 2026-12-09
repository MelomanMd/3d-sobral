#!/usr/bin/env python3
"""Source-safe multi-model optimization. Run --help; no third-party Python deps."""
import argparse
import csv
import datetime
import fnmatch
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

from glb import assert_preserved, inventory, preflight, repair_zero_tangents, sha256, texture_info

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
RUNS = REPO / 'model-sources' / 'optimization-runs'


def positive_size(value):
    number = int(value)
    if number < 16 or number > 8192:
        raise argparse.ArgumentTypeError('Texture size must be between 16 and 8192')
    return number


def ratios_arg(value):
    try:
        ratios = [float(x) for x in value.split(',')]
    except ValueError as error:
        raise argparse.ArgumentTypeError('Ratios must be comma-separated numbers') from error
    if not ratios or any(not math.isfinite(x) or not 0 < x <= 1 for x in ratios) or len(set(ratios)) != len(ratios):
        raise argparse.ArgumentTypeError('Ratios must be unique finite fractions in (0, 1]')
    return ratios


def source_path(value):
    p = (REPO / value).resolve()
    if not p.is_relative_to(REPO) or not p.is_file():
        raise ValueError(f'Input must be an existing repository file: {value}')
    return p


def plan(args):
    manifest = json.loads(args.manifest.read_text())
    if manifest.get('version') != 1 or not isinstance(manifest.get('models'), dict):
        raise ValueError('Expected manifest version 1 and a models object')
    selected = list(manifest['models']) if args.all else args.models
    if not selected or len(selected) != len(set(selected)):
        raise ValueError('Select unique model names with --models or --all')
    variants = ['desktop', 'mobile'] if args.variants == 'both' else [args.variants]
    jobs = []
    for name in selected:
        if name not in manifest['models'] or not re.fullmatch(r'[a-zA-Z0-9_-]+', name):
            raise ValueError(f'Unknown or unsafe model name: {name}')
        config = {**manifest.get('defaults', {}), **manifest['models'][name]}
        if args.normal_size is not None:
            config['normal_size'] = args.normal_size
        if args.map_size is not None:
            config['map_size'] = args.map_size
        config.setdefault('source_kind', 'unspecified')
        if not isinstance(config.get('reduce_nodes'), list) or not config['reduce_nodes']:
            raise ValueError(f'{name}: reduce_nodes must be a nonempty pattern list')
        if not isinstance(config.get('product_id'), str):
            raise ValueError(f'{name}: product_id is required for real-app verification')
        if not all(isinstance(p, str) for p in config['reduce_nodes']) or not isinstance(config.get('node_ratios', {}), dict):
            raise ValueError('Expected reduce_nodes string patterns and a node_ratios object')
        for value in config.get('node_ratios', {}).values():
            if not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 < value <= 1:
                raise ValueError('node_ratios values must be finite fractions in (0, 1]')
        positive_size(str(config['normal_size']))
        if config.get('texture_size') is not None:
            positive_size(str(config['texture_size']))
        for weld in [config.get('weld_distance', 0), *config.get('node_weld_distances', {}).values()]:
            if not isinstance(weld, (int, float)) or not math.isfinite(weld) or weld < 0:
                raise ValueError('Weld distances must be finite and nonnegative')
        if config.get('map_size') is not None:
            positive_size(str(config['map_size']))
        maximum_misses = config.get('max_missed_fraction', 0.01)
        if not isinstance(maximum_misses, (int, float)) or not math.isfinite(maximum_misses) or not 0 <= maximum_misses <= 0.05:
            raise ValueError('max_missed_fraction must be between 0 and 0.05 of atlas texels')
        for key in ['cage_fraction', 'ray_fraction']:
            if not isinstance(config.get(key), (float, int)) or not math.isfinite(config[key]) or config[key] <= 0:
                raise ValueError(f'{key} must be a positive finite distance fraction')
        maps = {key: str(source_path(value)) for key, value in config.get('fabric_maps', {}).items()}
        if set(maps) - {'url', 'detailUrl', 'shadeUrl', 'pbrUrl'}:
            raise ValueError('Unknown fabric map binding')
        if any(Path(p).suffix.lower() != '.png' for p in maps.values()):
            raise ValueError('External semantic maps must be lossless PNG inputs')
        if len({Path(p).name for p in set(maps.values())}) != len(set(maps.values())):
            raise ValueError('External map basenames collide')
        for variant in variants:
            source = source_path(config['sources'][variant])
            doc = preflight(source)
            mesh_names = [n['name'] for n in doc['nodes'] if 'mesh' in n]
            for pattern in [*config['reduce_nodes'], *config.get('node_ratios', {})]:
                if not isinstance(pattern, str) or not any(fnmatch.fnmatchcase(n, pattern) for n in mesh_names):
                    raise ValueError(f'{name}/{variant}: node pattern does not match any mesh: {pattern}')
            colorways = {}
            for control, palette in config.get('colorway_sources', {}).items():
                if not re.fullmatch(r'[a-zA-Z0-9_-]+', control):
                    raise ValueError('Unsafe colorway control name')
                colorways[control] = {}
                for color, paths in palette.items():
                    if not re.fullmatch(r'#[a-fA-F0-9]{6}', color):
                        raise ValueError('Colorway keys must be six-digit hex colors')
                    image = source_path(paths[variant])
                    if image.suffix.lower() not in ('.jpg', '.jpeg'):
                        raise ValueError('Standalone colorways currently require JPEG inputs')
                    colorways[control][color.lower()] = str(image)
            if colorways and not config.get('texture_size'):
                raise ValueError('Colorway processing requires an explicit texture_size')
            for ratio in args.ratios:
                tag = format(ratio * 100, '.8f').rstrip('0').rstrip('.').replace('.', 'p')
                jobs.append({'name': name, 'variant': variant, 'ratio': ratio,
                             'id': f'{name}-{variant}-{tag}pct-normal{config["normal_size"]}',
                             'source': str(source), 'source_sha256': sha256(source),
                             'config': config, 'maps': maps, 'colorways': colorways,
                             'colorway_hashes': {control: {color: sha256(p) for color, p in palette.items()} for control, palette in colorways.items()},
                             'map_hashes': {k: sha256(p) for k, p in maps.items()}})
    if len({j['id'] for j in jobs}) != len(jobs):
        raise ValueError('Trial identifiers collide; choose distinguishable retention ratios')
    return jobs


def command(argv, log):
    with Path(log).open('w') as stream:
        result = subprocess.run([str(x) for x in argv], cwd=REPO, stdout=stream, stderr=subprocess.STDOUT)
    if result.returncode:
        tail = Path(log).read_text(errors='replace')[-5000:]
        raise RuntimeError(f'Command failed ({result.returncode}); see {log}\n{tail}')


def validate_asset(tool, asset, log):
    command([tool, 'validate', asset, '--format', 'csv'], log)
    # Do not rely solely on the CLI exit code for glTF validator findings.
    rows = list(csv.reader(Path(log).read_text().splitlines()))
    errors = [row for row in rows if len(row) >= 3 and row[2].strip() == '0']
    if errors:
        raise RuntimeError(f'glTF validation errors in {asset}: {errors}; see {log}')


def fingerprint(jobs, args):
    tooling = {str(p.relative_to(HERE)): sha256(p) for p in HERE.glob('*.py')}
    tooling.update({str(p.relative_to(HERE)): sha256(p) for p in HERE.glob('*.mjs')})
    app_files = [p for p in (REPO / 'src').rglob('*') if p.is_file() and p.suffix in ('.js', '.css', '.glsl')]
    app_files += [REPO / p for p in ['index.html', 'vite.config.js', 'package-lock.json']]
    app = {str(p.relative_to(REPO)): sha256(p) for p in app_files if p.is_file()}
    versions = {tool: subprocess.check_output([tool, '--version'], text=True).splitlines()[0] for tool in [args.blender, args.gltf_transform]}
    payload = {'jobs': jobs, 'tooling': tooling, 'app': app, 'versions': versions, 'threads': args.threads,
               'chrome_path': os.environ.get('CHROME_PATH'), 'skip_browser': args.skip_browser,
               'blender': args.blender, 'gltf_transform': args.gltf_transform}
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def verify_inputs(job):
    if sha256(job['source']) != job['source_sha256']:
        raise RuntimeError('Source changed during processing; refusing to accept results')
    for key, path in job['maps'].items():
        if sha256(path) != job['map_hashes'][key]:
            raise RuntimeError(f'External source map changed: {path}')
    for control, palette in job.get('colorways', {}).items():
        for color, path in palette.items():
            if sha256(path) != job['colorway_hashes'][control][color]:
                raise RuntimeError(f'External colorway source changed: {path}')


def stage(directory, name, action, outputs, resume):
    marker = directory / f'{name}.complete.json'
    if resume and marker.exists():
        recorded = json.loads(marker.read_text())
        if all(Path(p).is_file() and sha256(p) == digest for p, digest in recorded.items()) and recorded:
            print(f'  {name}: cached', flush=True)
            return
        raise RuntimeError(f'Cached stage artifacts changed: {marker}; start a fresh run')
    # Interrupted stages may have partial outputs, but only inside this isolated job.
    print(f'  {name}', flush=True)
    action()
    paths = outputs() if callable(outputs) else outputs
    if not paths or any(not Path(p).is_file() for p in paths):
        raise RuntimeError(f'Stage {name} did not produce its expected artifacts')
    marker.write_text(json.dumps({str(p): sha256(p) for p in paths}, indent=2))


def check_triangle_budgets(report):
    for mesh in report['meshes']:
        target = math.ceil(mesh['source_triangles'] * mesh['requested_ratio'])
        upper = min(mesh['source_triangles'], target + 2)
        if not target <= mesh['triangles'] <= upper:
            raise RuntimeError(f"{mesh['node']}: achieved {mesh['triangles']} triangles, but source-relative budget is {target}–{upper}; inspect topology instead of silently relabelling this retention")


def process_job(job, run, args):
    directory = run / job['id']
    directory.mkdir(exist_ok=True)
    job = {**job, 'directory': str(directory)}
    job_file = directory / 'job.json'
    job_file.write_text(json.dumps(job, indent=2))
    plain = directory / 'plain.glb'
    final = directory / 'final-draco-jpeg90-webp90.glb'
    print(job['id'], flush=True)
    def bake():
        command([args.blender, '-b', '-t', str(args.threads), '--python', HERE / 'blender_optimize.py', '--', job_file], directory / 'blender.log')
        if job['config'].get('enforce_triangle_budget'):
            check_triangle_budgets(json.loads((directory / 'bake-report.json').read_text()))
        repaired = repair_zero_tangents(plain)
        (directory / 'tangent-repair.json').write_text(json.dumps({'zero_tangents_repaired': repaired}))
        assert_preserved(job['source'], plain)
    stage(directory, 'bake', bake,
          lambda: [plain, directory / 'bake-report.json', directory / 'tangent-repair.json', *directory.glob('normal-*.png'), *directory.glob('maps/*.png')], args.resume)
    jpeg = directory / 'jpeg90.glb'
    webp = directory / 'jpeg90-webp90.glb'
    def compress():
        if job['config'].get('texture_size'):
            command(['node', HERE / 'texture_prepare.mjs', 'glb', plain, jpeg,
                     str(job['config']['texture_size']), args.gltf_transform], directory / 'jpeg.log')
        else:
            command([args.gltf_transform, 'jpeg', plain, jpeg, '--formats', 'jpeg', '--quality', '90'], directory / 'jpeg.log')
        # Only color/normal slots, not packed data maps or semantic masks.
        command([args.gltf_transform, 'webp', jpeg, webp, '--quality', '90', '--effort', '100',
                 '--slots', '{baseColorTexture,emissiveTexture,normalTexture}'], directory / 'webp.log')
        command([args.gltf_transform, 'draco', webp, final, '--quantize-position', '14', '--quantize-normal', '12', '--quantize-texcoord', '16'], directory / 'draco.log')
        assert_preserved(plain, final)
        limit = job['config'].get('texture_size')
        if limit and any(not i['dimensions'] or max(i['dimensions']) > limit for i in inventory(final)['images']):
            raise RuntimeError('Final embedded texture dimensions exceed configured budget')
        if job.get('colorways'):
            (directory / 'colorways').mkdir(exist_ok=True)
            for control, palette in job['colorways'].items():
                for color, src in palette.items():
                    stem = f'{control}-{color[1:]}'
                    command(['node', HERE / 'texture_prepare.mjs', 'colorway', src,
                             directory / 'colorways' / f'{stem}-jpeg90.jpg', str(limit), args.gltf_transform,
                             directory / 'colorways' / f'{stem}-jpeg90-webp90.webp'], directory / f'colorway-{stem}.log')
    stage(directory, 'compression', compress, lambda: [jpeg, webp, final, *directory.glob('colorways/*')], args.resume)
    def validate():
        for label, asset in [('plain', plain), ('final', final)]:
            validate_asset(args.gltf_transform, asset, directory / f'{label}-validation.log')
        if 'KHR_draco_mesh_compression' not in inventory(final)['extensions']:
            raise RuntimeError('Final asset is missing required Draco compression')
        browser_job = {**job, 'candidate': str(final),
                       'expected_counts': {label: {key: inventory(asset)[key] for key in ['triangles', 'vertices']} for label, asset in [('baseline', job['source']), ('candidate', final)]},
                       'output_maps': {k: str(directory / 'maps' / Path(p).name) for k, p in job['maps'].items()},
                       'output_colorways': {control: {color: str(directory / 'colorways' / f'{control}-{color[1:]}-jpeg90-webp90.webp') for color in palette} for control, palette in job.get('colorways', {}).items()}}
        (directory / 'browser-job.json').write_text(json.dumps(browser_job, indent=2))
        if not args.skip_browser:
            command(['node', HERE / 'verify_app.mjs', directory / 'browser-job.json'], directory / 'browser.log')
    expected = [directory / 'plain-validation.log', directory / 'final-validation.log', directory / 'browser-job.json']
    if not args.skip_browser:
        expected.append(directory / 'browser-report.json')
    def validation_outputs():
        return [*expected, *directory.glob('baseline/*.png'), *directory.glob('candidate/*.png'), *([directory / 'compare.html'] if not args.skip_browser else [])]
    stage(directory, 'validation', validate, validation_outputs, args.resume)
    verify_inputs(job)
    source = inventory(job['source'])
    candidate = inventory(final)
    external_before = {k: texture_info(Path(p).read_bytes()) for k, p in job['maps'].items()}
    external_after = {k: texture_info((directory / 'maps' / Path(p).name).read_bytes()) for k, p in job['maps'].items()}
    report = {'id': job['id'], 'source_kind': job['config']['source_kind'], 'source': source, 'plain': inventory(plain), 'candidate': candidate,
              'actual_triangle_retention': candidate['triangles'] / source['triangles'],
              'actual_vertex_retention': candidate['vertices'] / source['vertices'],
              'colorway_sources': job.get('colorways', {}),
              'candidate_colorways': {control: {color: texture_info((directory / 'colorways' / f'{control}-{color[1:]}-jpeg90-webp90.webp').read_bytes()) for color in palette} for control, palette in job.get('colorways', {}).items()},
              'texture_budget': job['config'].get('texture_size'),
              'external_maps_source': external_before, 'external_maps_candidate': external_after,
              'source_download_bytes': source['bytes'] + sum(i['bytes'] for i in external_before.values()),
              'candidate_download_bytes': candidate['bytes'] + sum(i['bytes'] for i in external_after.values()),
              'estimated_source_texture_gpu_bytes': sum(i.get('estimated_rgba8_mip_bytes', 0) for i in [*source['images'], *external_before.values()]),
              'estimated_candidate_texture_gpu_bytes': sum(i.get('estimated_rgba8_mip_bytes', 0) for i in [*candidate['images'], *external_after.values()]),
              'automated_app_checks': 'skipped' if args.skip_browser else 'passed',
              'visual_acceptance': 'pending', 'active_asset_changed': False,
              'gpu_estimate_assumptions': 'Texture estimates assume RGBA8 plus full mip chain; exclude CPU, framebuffers and driver overhead. WebP/Draco transport size is not GPU residency.'}
    (directory / 'report.json').write_text(json.dumps(report, indent=2))
    return report


def write_summary(run, reports):
    (run / 'summary.json').write_text(json.dumps(reports, indent=2))
    lines = ['# Optimization candidates — visual approval pending', '', 'No active product/model URLs were changed.', '',
             '| Candidate | Triangles before → after | Vertices before → after | Download MiB before → after | App checks |',
             '| --- | ---: | ---: | ---: | --- |']
    for r in reports:
        comparison = 'compare.html' if r['automated_app_checks'] == 'passed' else 'report.json'
        lines.append(f'| [{r["id"]}]({r["id"]}/{comparison}) ([report]({r["id"]}/report.json)) | {r["source"]["triangles"]:,} → {r["candidate"]["triangles"]:,} | {r["source"]["vertices"]:,} → {r["candidate"]["vertices"]:,} | {r["source_download_bytes"]/2**20:.2f} → {r["candidate_download_bytes"]/2**20:.2f} | {r["automated_app_checks"]} |')
    lines += ['', 'Each candidate includes logs, source SHA256, normal-bake diagnostics and (unless skipped) matched real-app views plus browser metrics. The source_kind records whether the reference is an already-exported runtime baseline. Normal maps cannot restore lost silhouettes or fix UV/logo drift.', '', 'External maps remain lossless PNGs. Resizing is opt-in and changes sampled semantics; inspect boundaries. No shared-atlas overlap or perceived-quality guarantee is implied.']
    (run / 'README.md').write_text('\n'.join(lines) + '\n')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    select = parser.add_mutually_exclusive_group(required=True)
    select.add_argument('--models', nargs='+', help='Manifest model names')
    select.add_argument('--all', action='store_true')
    parser.add_argument('--manifest', type=Path, default=HERE / 'models.json', help='Paths inside manifests are repository-relative')
    parser.add_argument('--variants', choices=['desktop', 'mobile', 'both'], default='desktop')
    parser.add_argument('--ratios', type=ratios_arg, default=[0.5], help='Retention fractions for configured reduce_nodes; e.g. 0.5,0.25 (default 0.5)')
    parser.add_argument('--normal-size', type=positive_size)
    parser.add_argument('--map-size', type=positive_size, help='Opt-in maximum external PNG map dimension; default preserves originals')
    parser.add_argument('--inspect', action='store_true', help='Print inventories without running tools or writing files')
    parser.add_argument('--dry-run', action='store_true', help='Print source-checked job plans without running tools or writing files')
    parser.add_argument('--output', type=Path, help='New run directory below model-sources/optimization-runs/')
    parser.add_argument('--resume', action='store_true', help='Resume --output only if inputs, settings and tooling match')
    parser.add_argument('--skip-browser', action='store_true', help='Explicitly leave real-app checks unverified')
    parser.add_argument('--blender', default='blender')
    parser.add_argument('--gltf-transform', default='gltf-transform')
    parser.add_argument('--threads', type=int, default=8)
    args = parser.parse_args(argv)
    if args.threads < 1:
        parser.error('--threads must be positive')
    if args.resume and not args.output:
        parser.error('--resume requires --output')
    jobs = plan(args)
    if args.dry_run or args.inspect:
        print(json.dumps([{'id': j['id'], 'source_kind': j['config']['source_kind'], **inventory(j['source'])} for j in jobs] if args.inspect else jobs, indent=2))
        return 0
    needs_node = not args.skip_browser or any(j['config'].get('texture_size') or j.get('colorways') for j in jobs)
    for tool in (args.blender, args.gltf_transform, *(['node'] if needs_node else [])):
        if not shutil.which(tool):
            raise RuntimeError(f'Required executable not found: {tool}')
    run = args.output.resolve() if args.output else RUNS / (datetime.datetime.now().strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:8])
    if not run.is_relative_to(RUNS.resolve()) or run == RUNS.resolve():
        raise ValueError('Run output must be a child of model-sources/optimization-runs/')
    digest = fingerprint(jobs, args)
    if args.resume:
        if json.loads((run / 'run.json').read_text())['fingerprint'] != digest:
            raise RuntimeError('Resume inputs, settings or tooling differ; use a fresh run directory')
    else:
        run.mkdir(parents=True, exist_ok=False)
        versions = {tool: subprocess.check_output([tool, '--version'], text=True).splitlines()[0] for tool in [args.blender, args.gltf_transform]}
        (run / 'run.json').write_text(json.dumps({'fingerprint': digest, 'jobs': jobs, 'versions': versions,
            'git_status_before': subprocess.check_output(['git', 'status', '--short'], cwd=REPO, text=True)}, indent=2))
    print(f'Output: {run}', flush=True)
    reports = []
    try:
        for job in jobs:
            reports.append(process_job(job, run, args))
            write_summary(run, reports)
    except Exception as error:
        (run / 'failure.json').write_text(json.dumps({'error': str(error), 'completed_jobs': [r['id'] for r in reports]}, indent=2))
        raise
    for job in jobs:
        verify_inputs(job)
    (run / 'failure.json').unlink(missing_ok=True)
    print(f'Completed {len(reports)} candidate(s). Review {run / "README.md"}. No active assets changed.')
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (ValueError, KeyError, OSError, RuntimeError) as error:
        print(f'ERROR: {error}', file=sys.stderr)
        raise SystemExit(1)
