# NetPulse Architecture & Coding Standards

## Stack
- Backend: FastAPI under `/app`, served at `http://localhost:8000`.
- Frontend: React + Vite + TypeScript under `/frontend`, served at `http://localhost:5173`.
- Persistence: use `NETPULSE_STORAGE` to select `memory`, `mysql`, or `mongodb`.

## Frontend Conventions
- Keep HTTP requests centralized in `frontend/src/api/` and use `import.meta.env.VITE_API_BASE_URL`.
- Match request and response fields to the Pydantic models in `app/models.py` and route behavior in `app/routes/devices.py`.
- Use functional components and explicit loading, success, and error states for API interactions.
- Do not hardcode the API origin in components; configure it with `frontend/.env` and document it in `.env.example`.
- Never commit `.env` files; update the appropriate `.env.example` when adding variables.

## Backend Conventions
- Keep HTTP translation in routes, business rules in services, and persistence details in repositories.
- Preserve the shared `DeviceRepository` contract across in-memory, MySQL, and MongoDB implementations.
- Keep database credentials in environment variables; never add them to source code.