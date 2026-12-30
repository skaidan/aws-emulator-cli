## Problem
Comparing the same fidelity tests between emulator releases:
- Lambda core: 34/37 passing (v1.0.629) → 17/37 passing (v1.0.987)
- Neptune data: 17/20 passing (v1.0.629) → 0/34 passing (v1.0.987)

## Impact
aws-emulator-cli features that depend on these services may be affected. The roadmap (v0.18) asks to check whether awsemu features using Lambda or Neptune are affected, and open an emulator issue if one doesn't exist.

## Related
- aws-emulator-cli roadmap v0.18: "Regressions to report upstream"
- Emulator versions compared: v1.0.629 → v1.0.987
- Reporter: aws-emulator-cli (https://github.com/skaidan/aws-emulator-cli)
