# Relay on the platform

<!-- Sources:
kit:relay/README.md:1-22
relay:README.md:3-9
corral:README.md:3-8
kit:relay/deploy/deployment.yaml:6-9,13-15
-->

The reader can deploy Relay on the platform, then run the same Relay in a Corral sandbox.
The two ways release on separate lines: the manifests pin Relay 2.1.0, while the Corral sandbox image builds Relay 2.0.3, because Corral supports only the Relay 2.0 line.

## What the parts are

Relay is an open-source message relay that buffers events between services, so a slow or restarting consumer never loses data.
Producers write to Relay over HTTP, and consumers read at their own pace; Relay keeps every event on disk until each consumer has acknowledged it.

Corral is a runtime that runs untrusted programs in isolated sandboxes.
Each sandbox gets only the files, processes, and network destinations that its policy declares.

## How they fit

The recommended way runs Relay as a Deployment with one replica and the Recreate strategy; its container listens on port 7400, and its state sits on a PersistentVolumeClaim.
The second way builds `deploy/Containerfile.corral` into a Corral sandbox image for the same Relay, and the sandbox policy blocks all network egress by default.

## Why run them together

Relay decouples services that would otherwise call each other directly and fail together.
Corral keeps a program that needs real capabilities from getting unrestricted access to your systems.

## Ways to run it

**Raw manifests.** Apply everything with `kubectl apply -k deploy/`.

**Corral sandbox.** Build `deploy/Containerfile.corral`, push it, and create a sandbox from it; this way is experimental.

## Support

The Relay image is published by the Relay community, not by the kit maintainers.

## Where to go next

- Administrators start with the [Administrator guide](admin/index.md).
- Users start with the [User guide](user/index.md).
