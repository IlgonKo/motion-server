"""Inspect a Windows distribution without starting devices or Node-RED."""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import BadZipFile, ZipFile
from xml.etree import ElementTree


def inspect(root):
    required = [
        'motion_server.exe', 'config.example.txt', 'build-info.json',
        'register_service.ps1', 'Tools/service/MotionServerService.exe',
        'Tools/service/MotionServerService.default.xml',
        'Tools/service/dependency.json', 'Tools/service/WinSW-LICENSE.txt',
        'device/cmmt/config.example.txt', 'device/cpx_ap_i_ec/config.example.txt',
        'device/io_link/iodd',
        'Tools/axis_control_panel/axis_control_panel.exe',
        'Tools/io_control_panel/io_control_panel.exe',
        'Tools/gamepad_control_panel/gamepad_control_panel.exe',
        'Manual/Motion_Server_User_Manual_KR.md',
        'Manual/Motion_Server_Installation_Manual_Basic_Mode.md',
        'Manual/motion_server_api_basic.md', 'Manual/deployment_validation.md',
        'Manual/windows_service.md', 'Manual/release_1.0.md',
        '_internal/motion_server/api/schema/axis.json',
        '_internal/device/cmmt/esi', '_internal/device/cpx_ap_i_ec/esi',
        '_internal/device/io_link/iodd', 'Reference/cmmt_error_catalog.json',
        'Reference Clients/node_red/node-red-contrib-motion-server/package.json',
        'Reference Clients/node_red/node-red-contrib-motion-server/examples/flows',
        'AI Reference/docs/ai/README.md',
    ]
    errors = [f'Missing: {path}' for path in required if not (root/path).exists()]
    dependency = root/'Tools/service/dependency.json'
    wrapper = root/'Tools/service/MotionServerService.exe'
    if dependency.exists() and wrapper.exists():
        expected = json.loads(dependency.read_text(encoding='utf-8'))['sha256']
        if hashlib.sha256(wrapper.read_bytes()).hexdigest() != expected:
            errors.append('WinSW service executable checksum mismatch')
    for relative in ('_internal/device/cmmt/esi', '_internal/device/cpx_ap_i_ec/esi',
                     '_internal/device/io_link/iodd'):
        if not list((root/relative).rglob('*.xml')):
            errors.append(f'No XML catalog: {relative}')
    for stem in ('Motion_Server_User_Manual_KR', 'Motion_Server_Installation_Manual_Basic_Mode'):
        word = root/'Manual'/f'{stem}.docx'
        pdf = root/'Manual'/f'{stem}.pdf'
        if not word.exists():
            errors.append(f'Missing: Manual/{word.name}')
        else:
            try:
                with ZipFile(word) as archive:
                    core = ElementTree.fromstring(archive.read('docProps/core.xml'))
                version = core.find('{http://schemas.openxmlformats.org/package/2006/metadata/core-properties}version')
                if version is None or version.text != '2.0':
                    errors.append(f'Unreviewed manual revision: {word.name}')
            except (OSError, ValueError, KeyError, BadZipFile, ElementTree.ParseError):
                errors.append(f'Invalid DOCX: {word.name}')
        if not pdf.exists():
            errors.append(f'Missing: Manual/{pdf.name}')
        else:
            with pdf.open('rb') as stream:
                if stream.read(5) != b'%PDF-':
                    errors.append(f'Invalid PDF: {pdf.name}')
    if list(root.rglob('.env')):
        errors.append('Source .env included in Windows package')
    if not list((root/'_internal/pysoem').glob('*.pyd')):
        errors.append('PySOEM native module missing')
    files = []
    for path in sorted(root.rglob('*')):
        if path.is_file() and path.name != 'artifact-manifest.json':
            with path.open('rb') as stream:
                digest = hashlib.file_digest(stream, 'sha256').hexdigest()
            files.append({'path': path.relative_to(root).as_posix(), 'bytes': path.stat().st_size,
                          'sha256': digest})
    return errors, files


def load_build_info(root):
    """Read immutable build provenance, independent of the validator's checkout."""
    data = json.loads((root/'build-info.json').read_text(encoding='utf-8'))
    for key in ('version', 'source_commit', 'source_dirty', 'dependencies', 'built_at_utc'):
        if key not in data:
            raise ValueError(f'Missing build provenance field: {key}')
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('package', type=Path)
    args = parser.parse_args()
    root = args.package.resolve()
    if not root.is_dir():
        parser.error('Package directory does not exist')
    errors, files = inspect(root)
    try:
        build_info = load_build_info(root)
        transport = build_info.get('ethercat_transport', {})
        if not transport.get('soem') or '+motion.' not in transport.get('pysoem', ''):
            errors.append('Missing cyclic PySOEM build information')
        native = [f['sha256'] for f in files if f['path'].startswith('_internal/pysoem/')
                  and f['path'].endswith('.pyd')]
        if native != [transport.get('native_sha256')]:
            errors.append('Packaged PySOEM does not match the verified native module')
    except (OSError, ValueError) as exc:
        build_info = {}
        errors.append(f'Invalid build provenance: {exc}')
    report = {'build_info': build_info, 'errors': errors,
              'npcap_installer_included': bool(list((root/'Tools').glob('npcap-*.exe'))),
              'files': files}
    (root/'artifact-manifest.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(f'Package: {len(files)} files, {len(errors)} errors')
    for error in errors:
        print(error)
    return bool(errors)


if __name__ == '__main__':
    raise SystemExit(main())
