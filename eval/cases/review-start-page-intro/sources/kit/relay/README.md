# Relay recipe

This recipe deploys Relay, a logging tool, on the platform.

Everything lives in `relay/`. The `deploy/` directory holds the manifests and the
`Containerfile.corral` that builds a Corral sandbox image for the same Relay.

## Ways to run it

1. Raw manifests (recommended): `kubectl apply -k deploy/`. The Deployment runs one
   replica, and its state sits on a PersistentVolumeClaim.
2. Corral sandbox (experimental): build `deploy/Containerfile.corral`, push it, and
   create a sandbox from it. The sandbox policy blocks all network egress by default.

## Versions

The manifests pin Relay 2.1.0. The Corral sandbox image builds Relay 2.0.3, because
Corral supports only the Relay 2.0 line, so the two ways release on separate lines.

## Support

The Relay image is published by the Relay community, not by the kit maintainers.
