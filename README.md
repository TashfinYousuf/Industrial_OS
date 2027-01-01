# Industrial OS — Industrial Operations Intelligence

> An early-stage industrial operations platform with API endpoints for production, authentication, persistence and AI-agent services.

## Overview
This repository contains the current source and supporting assets. Treat this as an evolving project; assess each capability against source, configuration and tests on the target branch.

## Capability areas
An early-stage industrial operations platform with API endpoints for production, authentication, persistence and AI-agent services.

## Technology and structure
Python backend; FastAPI-style API; database models; Docker Compose infrastructure.

## Documentation
- [Documentation index](docs/README.md)
- [Engineering, architecture and security notes](docs/ENGINEERING_AND_PRODUCT_NOTES.md)

## Development
Read repository-specific agent instructions, manifests, environment examples and CI workflows before making changes. Use isolated local resources and synthetic test data. Run configured checks and tests before opening a pull request.

## Security and responsible use
- Industrial control safety.
- OT/IT network segmentation.
- Command authorization.
- Fail-safe behavior.
- Audit logs.
- Availability.
- Secrets.
- No unverified direct actuator control..
Never commit secrets, production data, private keys or unredacted user records. Treat external content and model output as untrusted. Enforce authorization server-side and require human approval for consequential actions.

## Project status
This README documents source-level scope; it does not assert production readiness, certification, deployment or general availability. Verify external integrations and deployment independently.
