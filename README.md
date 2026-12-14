# MeshGate

A dependency-free Python CLI for checking GLB 2.0 containers before handing them to an asset pipeline. It reports file hashes, embedded-buffer bounds and basic asset counts, and can stage a verified copy without overwriting the destination. It never fetches external URLs or modifies the source asset.

## Usage (Python 3.10+)

```sh
python meshgate.py audit model.glb
python meshgate.py stage model.glb inputs/model.glb --sha256 <expected-hash>
python -m unittest discover -s tests -v
```

The audit result is JSON. A structural failure exits with status 1. URI references produce warnings and are not fetched. Staging rejects such references, checks the expected digest, and requires a filesystem supporting hard links. Keep source and destination directories trusted and use normal operating-system permissions.

## Scope and limitations

This is a preflight tool, not a full glTF schema validator, malware scanner, path sandbox, geometry repairer, or Blender replacement. It does not validate accessor semantics, textures, extension payloads, physical dimensions, topology or visual quality. Use the official [Khronos glTF Validator](https://github.com/KhronosGroup/glTF-Validator) and your DCC's checks for those tasks. The included test fixtures are generated locally; no third-party models are included.

## Contributions

Report reproducible failures using synthetic assets or redistributable minimal fixtures. Include the command, Python version, expected result and actual result. Never upload private assets or credentials. Changes should include tests. See CONTRIBUTING.md.

## License

MIT.
