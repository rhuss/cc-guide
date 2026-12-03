# Relay on the platform: guide spec

## Why

**Problem.**
Your services call each other directly, so when one consumer is slow or restarts, the services that depend on it fail with it and events get lost (relay:README.md:3-9).

**Outcome.**
You run Relay between your services on the platform: producers keep writing while a consumer restarts, and no event is lost (relay:README.md:3-6, kit:relay/README.md:8-11).

**Use cases.**
- (author) A checkout service keeps accepting orders while the billing service restarts; Relay holds the order events until billing reads them (relay:README.md:3-6).
- (author) A service that must handle untrusted plug-ins runs Relay in a Corral sandbox, so Relay gets only the network destinations its policy allows (corral:README.md:3-8).

**Components.**
- *Relay* is an open-source message relay that buffers events between services (relay:README.md:3).
- *Corral* is a runtime that runs untrusted programs in isolated sandboxes (corral:README.md:3).

**Fit.**
The recipe runs Relay as a single-replica Deployment with its state on a PersistentVolumeClaim, or as a Corral sandbox built from `deploy/Containerfile.corral` (kit:relay/README.md:8-13).

**Why this combination.**
Relay decouples services that would otherwise fail together; Corral keeps Relay from getting unrestricted access to your systems (relay:README.md:8-9, corral:README.md:7-8).

**Status and limits.**
The manifests pin Relay 2.1.0 and the sandbox image builds Relay 2.0.3, so the two ways release on separate lines; the image is published by the Relay community (kit:relay/README.md:15-22).

## Purpose

Administrators install Relay on the platform; users connect their services to it.
