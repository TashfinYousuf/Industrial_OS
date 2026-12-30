# Industrial OS

**An extensible foundation for intelligent industrial operations.**

Industrial OS is an early software foundation exploring digital workflows and AI-assisted visibility for industrial and production environments.

## Current repository structure

- `backend/app/main.py`: backend entry point.
- `backend/app/api/v1/production.py`: versioned production API.
- `backend/app/core/auth.py`: authentication primitives.
- `backend/app/core/database.py`: persistence integration.
- `backend/app/models/schemas.py` and `backend/app/schemas.py`: data contracts.
- `backend/app/services/ai_agent.py`: AI service logic.
- `infrastructure/docker-compose.yml`: container infrastructure.
- `frontend/`: frontend workspace placeholder.

## Product direction

The long-term direction is a governed platform for production visibility, equipment/work-order tracking, operational events, exception detection, human-reviewed recommendations and ERP/MES/IoT integrations. These are roadmap directions, not claims that every capability is implemented.

## Architecture principles

- Model equipment, production orders, events and work cells explicitly.
- Make ingestion idempotent and preserve event provenance.
- Separate read-only recommendations from state-changing commands.
- Require role-scoped authorization and human approval for safety-critical operations.
- Design for network interruptions, bounded queues and observable synchronization.
- Preserve auditable records for critical actions.

## Development

Review `backend/requirements.txt` and `infrastructure/docker-compose.yml` for runtime configuration. Use synthetic development data and environment-based credentials.

## Safety boundary

This repository is not a certified safety controller or replacement for PLC/SCADA interlocks. AI must not directly actuate machinery or override established safety systems. Deployment requires domain engineering review, hazard analysis, validation and controlled commissioning.

## Status

Early-stage backend and infrastructure scaffold; the frontend directory is a placeholder. Do not describe it as a complete production application.

Part of the HRT Labs research and product portfolio.
